import hashlib
import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from collections.abc import Callable
from typing import Annotated

import anthropic
import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from clearpath.classification import (
    ClassificationError,
    ClassificationResult,
    ClaudeClassifier,
    GeminiClassifier,
)
from clearpath.checklist import Checklist, ChecklistLine, get_checklist_builder
from clearpath.config import get_settings
from clearpath.db import get_engine, get_session, init_db
from clearpath.duty import Estimate, EstimateError, EstimateItem, Rates, estimate, money
from clearpath.extraction import (
    ClaudeInvoiceExtractor,
    ExtractionError,
    GeminiInvoiceExtractor,
    InvoiceExtraction,
    LineItem,
    ProviderError,
)
from clearpath.fx import MARKET_SOURCE, RateSources, ethiopian_today, live_sources, rate_is_current, refresh_customs_rates
from clearpath.knowledge import get_knowledge
from clearpath.printed_codes import NOTE as PRINTED_NOTE, OTHER_NOTE, match_printed_code, other_line
from clearpath.process import Process, TrackedNumber, build_process
from clearpath.tracking import CARRIERS, KIND_LABELS, TrackingError, identify
from clearpath.accounts import OptionalUserDep, own_shipment, require_active
from clearpath.credits import charge_shipment, check_can_use
from clearpath.accounts import router as accounts_router
from clearpath.billing import router as billing_router
from clearpath.telebirr import router as telebirr_router
from clearpath.live_tracking import OCEAN_SCAC, PROVIDER, LiveStatus, LiveTrackingError, ShipsGoClient, stages_reached
from clearpath.reference import load_if_empty
from clearpath.world import (
    ETHIOPIA,
    Country,
    CountryOut,
    WitsClient,
    WitsError,
    WitsRate,
    WorldEstimate,
    countries,
    country_out,
    get_country,
    reporter_lock,
    vat_for,
    vat_table,
    world_estimate,
)
from clearpath.models import (
    Document,
    DocumentFingerprint,
    ExchangeRate,
    Extraction,
    HsHeading,
    LineClassification,
    LineReview,
    LiveTracking,
    Shipment,
    ShipmentDestination,
    ShipmentProcess,
    ShipmentStage,
    ShipmentTracking,
    TariffLine,
    WorldTariffLoad,
    WorldTariffRate,
)
from clearpath.report import LineCode, build_report
from clearpath.schemas import (
    ChecklistRequest,
    ClassifyRequest,
    DocumentChecklistRequest,
    DocumentEstimateRequest,
    EstimateRequest,
    LineClassificationOut,
    LineReviewIn,
    LineReviewOut,
    ManualInvoiceIn,
    ManualInvoiceOut,
    ProcessModeIn,
    StageDoneIn,
    TrackingIn,
    TrackingOut,
    DocumentKind,
    DocumentOut,
    ExchangeRateOut,
    ExtractionOut,
    HsHeadingOut,
    DestinationIn,
    ShipmentCreate,
    ShipmentOut,
    TariffLineOut,
)

AI_OFF_IN_DEMO = (
    "In the public demo the AI only handles the sample invoices. Pick each HS code with the pencil (search by "
    "product name or code) or in Tariff lookup."
)

ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}

SessionDep = Annotated[Session, Depends(get_session)]


def get_extractor() -> ClaudeInvoiceExtractor | GeminiInvoiceExtractor:
    settings = get_settings()
    if settings.extraction_provider == "gemini":
        if settings.gemini_api_key is None:
            raise HTTPException(503, "Extraction is not configured: set GEMINI_API_KEY in backend/.env")
        client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
        return GeminiInvoiceExtractor(
            client, model=settings.gemini_model, fallback_models=tuple(settings.gemini_fallback_models)
        )
    if settings.anthropic_api_key is None:
        raise HTTPException(503, "Extraction is not configured: set ANTHROPIC_API_KEY in backend/.env")
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())
    return ClaudeInvoiceExtractor(client, model=settings.extraction_model, effort=settings.extraction_effort)


ExtractorDep = Annotated[ClaudeInvoiceExtractor | GeminiInvoiceExtractor, Depends(get_extractor)]


def get_classifier() -> ClaudeClassifier | GeminiClassifier:
    settings = get_settings()
    knowledge = get_knowledge()
    if settings.extraction_provider == "gemini":
        if settings.gemini_api_key is None:
            raise HTTPException(503, "Classification is not configured: set GEMINI_API_KEY in backend/.env")
        client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
        return GeminiClassifier(
            client, knowledge, settings.gemini_model, fallback_models=tuple(settings.gemini_fallback_models)
        )
    if settings.anthropic_api_key is None:
        raise HTTPException(503, "Classification is not configured: set ANTHROPIC_API_KEY in backend/.env")
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())
    return ClaudeClassifier(client, knowledge, model=settings.extraction_model, effort=settings.extraction_effort)


ClassifierDep = Annotated[ClaudeClassifier | GeminiClassifier, Depends(get_classifier)]


def get_live_client() -> ShipsGoClient | None:
    """The live tracking provider, or None when live tracking is off (LIVE_TRACKING) or has no token."""
    settings = get_settings()
    if not settings.live_tracking or settings.shipsgo_api_token is None:
        return None
    return ShipsGoClient(settings.shipsgo_api_token.get_secret_value(),
                         http=httpx.Client(base_url=settings.shipsgo_base_url, timeout=20.0))


LiveClientDep = Annotated[ShipsGoClient | None, Depends(get_live_client)]


def rate_sources() -> RateSources | None:
    """Where the day's exchange rates come from; None when they are not checked (LIVE_EXCHANGE_RATES)."""
    return live_sources() if get_settings().live_exchange_rates else None


def with_local_currency(result: WorldEstimate, country: Country, sources: RateSources | None) -> WorldEstimate:
    """Add the duty and VAT in the country's own currency, at the day's market rate."""
    local = country.currency
    if not local or local == result.currency.upper() or sources is None or sources.market is None:
        return result
    market = sources.market()
    rate = market.rate(result.currency, local) if market else None
    if rate is None:
        return result

    def convert(value: Decimal) -> Decimal:
        return money(value * rate)

    return result.model_copy(update={
        "local_currency": local, "local_rate": rate.quantize(Decimal("0.000001")),
        "local_rate_date": market.day, "local_rate_source": MARKET_SOURCE,
        "local_customs_value": convert(result.customs_value), "local_duty": convert(result.duty),
        "local_vat": convert(result.vat), "local_total": convert(result.total),
    })


def get_wits_client() -> WitsClient:
    return WitsClient()


WitsDep = Annotated[WitsClient, Depends(get_wits_client)]

WORLD_TARIFF_MAX_AGE = timedelta(days=90)


def world_rates(session: Session, client: WitsClient | None, country: Country) -> tuple[int, dict[str, WitsRate]]:
    """The country's WITS tariff from the database, downloaded first when missing or old.

    client None: only what is stored (no download), 409 when nothing is."""
    reporter = country.wits
    if reporter is None:
        raise HTTPException(422, f"No tariff data for {country.name}: duties cannot be estimated.")

    def stored() -> tuple[WorldTariffLoad | None, dict[str, WitsRate]]:
        load = session.get(WorldTariffLoad, reporter)
        if load is None:
            return None, {}
        rows = session.scalars(select(WorldTariffRate).where(WorldTariffRate.reporter == reporter))
        return load, {r.hs6: WitsRate(r.rate, r.min_rate, r.max_rate, r.lines, r.non_ad_valorem) for r in rows}

    def fresh(load: WorldTariffLoad | None) -> bool:
        if load is None:
            return False
        loaded = load.loaded_at if load.loaded_at.tzinfo else load.loaded_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - loaded < WORLD_TARIFF_MAX_AGE

    load, rates = stored()
    if fresh(load) or (client is None and load is not None):
        return load.year, rates
    if client is None:
        raise HTTPException(409, f"{country.name}'s tariff is not downloaded yet")
    with reporter_lock(reporter):
        session.expire_all()
        load, rates = stored()  # another request may have just downloaded it
        if fresh(load):
            return load.year, rates
        try:
            year, downloaded = client.fetch(reporter)
        except WitsError as error:
            if load is not None:  # an older copy is better than nothing
                return load.year, rates
            raise HTTPException(503, f"Could not get {country.name}'s tariff from WITS: {error}. "
                                     "Try again in a minute.") from error
        session.query(WorldTariffRate).filter(WorldTariffRate.reporter == reporter).delete()
        session.add_all(WorldTariffRate(reporter=reporter, hs6=code, rate=r.average, min_rate=r.minimum,
                                        max_rate=r.maximum, lines=r.lines, non_ad_valorem=r.non_ad_valorem)
                        for code, r in downloaded.items())
        if load is None:
            load = WorldTariffLoad(reporter=reporter, year=year, lines=len(downloaded))
            session.add(load)
        load.year, load.lines, load.loaded_at = year, len(downloaded), datetime.now(timezone.utc)
        session.commit()
        return year, downloaded


def preload_world_rates(client: WitsClient, code: str) -> None:
    """Download a destination's tariff in the background, so the estimate is ready when the user gets there."""
    country = get_country(code)
    if country is None or country.code == ETHIOPIA or country.wits is None:
        return
    with Session(get_engine()) as session:
        try:
            world_rates(session, client, country)
        except HTTPException:
            pass  # the estimate will say so


def get_preloader() -> Callable[[WitsClient, str], None]:
    return preload_world_rates


PreloadDep = Annotated[Callable[[WitsClient, str], None], Depends(get_preloader)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with Session(get_engine()) as session:  # a fresh deployment starts with an empty database
        load_if_empty(session)
    yield


@lru_cache
def sample_fingerprints(samples_dir: Path) -> frozenset[str]:
    """SHA-256 of each fictional sample invoice: the only files a public demo accepts."""
    return frozenset(hashlib.sha256(path.read_bytes()).hexdigest() for path in samples_dir.glob("*.pdf"))


@lru_cache
def saved_demo_results(path: Path) -> dict[str, dict]:
    """Saved AI results for the sample invoices, by file SHA-256 (data/demo/results.json)."""
    return json.loads(path.read_text(encoding="utf-8"))["samples"] if path.exists() else {}


def create_app(*, run_startup: bool = True) -> FastAPI:
    app = FastAPI(title="ClearPath API", version="0.1.0", lifespan=lifespan if run_startup else None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_origin_regex=get_settings().cors_origin_regex,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(accounts_router)
    app.include_router(billing_router)
    app.include_router(telebirr_router)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "demo_mode": get_settings().demo_mode}

    # --- Reference data -------------------------------------------------

    @app.get("/tariff/search", response_model=list[TariffLineOut])
    def search_tariff(
        session: SessionDep,
        q: Annotated[str, Query(min_length=2, description="HS code prefix or words in the description")],
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        q = q.strip()
        digits = q.replace(".", "").replace(" ", "")
        if digits.isdigit():
            # A code printed abroad (often 10 digits) may not exist here: fall back to its
            # first 8, then 6 digits, so the Ethiopian lines under it are listed to pick from.
            for prefix in dict.fromkeys(p for p in (digits, digits[:8], digits[:6]) if p):
                stmt = select(TariffLine).where(TariffLine.hs_code.startswith(prefix))
                lines = session.scalars(stmt.order_by(TariffLine.hs_code).limit(limit)).all()
                if lines or len(prefix) <= 6:
                    return lines
        # Words: rank with the tariff index (legal heading texts + line descriptions).
        codes = get_knowledge().search_lines(q, limit)
        rows = {line.hs_code: line for line in session.scalars(select(TariffLine).where(TariffLine.hs_code.in_(codes)))}
        return [rows[code] for code in codes if code in rows]

    @app.get("/tariff/{hs_code}", response_model=TariffLineOut)
    def get_tariff_line(hs_code: str, session: SessionDep):
        line = session.get(TariffLine, hs_code.replace(".", ""))
        if line is None:
            raise HTTPException(404, f"HS code {hs_code} not found in the tariff")
        return line

    @app.get("/hs/{code}/children", response_model=list[HsHeadingOut])
    def hs_children(code: str, session: SessionDep):
        """Chapters for code 'root', or the headings of a 2-digit chapter."""
        if code == "root":
            stmt = select(HsHeading).where(HsHeading.level == 2)
        else:
            stmt = select(HsHeading).where(HsHeading.level == 4, HsHeading.code.startswith(code))
        return session.scalars(stmt.order_by(HsHeading.code)).all()

    @app.get("/exchange-rates/latest", response_model=list[ExchangeRateOut])
    def latest_exchange_rates(session: SessionDep):
        latest = session.scalar(select(func.max(ExchangeRate.rate_date)))
        if latest is None:
            return []
        stmt = select(ExchangeRate).where(ExchangeRate.rate_date == latest).order_by(ExchangeRate.currency)
        return session.scalars(stmt).all()

    # --- Shipments and documents -----------------------------------------

    @app.get("/countries", response_model=list[CountryOut])
    def list_countries():
        """Every country a shipment can be imported into. Ethiopia has the full treatment, the rest duty only."""
        return [country_out(c) for c in countries().values()]

    def _country_or_422(code: str) -> Country:
        country = get_country(code)
        if country is None:
            raise HTTPException(422, f"Unknown country code {code!r}")
        return country

    def _set_destination(session: Session, shipment: Shipment, country: Country) -> None:
        row = session.get(ShipmentDestination, shipment.id)
        if country.code == ETHIOPIA:
            if row is not None:
                session.delete(row)
        elif row is None:
            session.add(ShipmentDestination(shipment_id=shipment.id, country=country.code))
        else:
            row.country = country.code

    @app.post("/shipments", response_model=ShipmentOut, status_code=201)
    def create_shipment(body: ShipmentCreate, session: SessionDep, wits: WitsDep, preload: PreloadDep,
                        background: BackgroundTasks, user: OptionalUserDep):
        require_active(user)
        country = _country_or_422(body.destination)
        shipment = Shipment(reference=body.reference)
        session.add(shipment)
        session.flush()
        _set_destination(session, shipment, country)
        own_shipment(session, shipment, user)
        session.commit()
        session.refresh(shipment)
        if country.code != ETHIOPIA:
            background.add_task(preload, wits, country.code)
        return shipment

    @app.put("/shipments/{shipment_id}/destination", response_model=ShipmentOut)
    def set_destination(shipment_id: str, body: DestinationIn, session: SessionDep, wits: WitsDep,
                        preload: PreloadDep, background: BackgroundTasks):
        """Change the country the goods are imported into."""
        shipment = session.get(Shipment, shipment_id)
        if shipment is None:
            raise HTTPException(404, "Shipment not found")
        country = _country_or_422(body.country)
        _set_destination(session, shipment, country)
        session.commit()
        session.expire(shipment)
        if country.code != ETHIOPIA:
            background.add_task(preload, wits, country.code)
        return session.get(Shipment, shipment_id)

    def _destination(session: Session, shipment_id: str) -> Country:
        row = session.get(ShipmentDestination, shipment_id)
        return get_country(row.country if row else ETHIOPIA) or get_country(ETHIOPIA)

    @app.get("/shipments/{shipment_id}", response_model=ShipmentOut)
    def get_shipment(shipment_id: str, session: SessionDep):
        shipment = session.get(Shipment, shipment_id)
        if shipment is None:
            raise HTTPException(404, "Shipment not found")
        return shipment

    @app.post("/shipments/{shipment_id}/documents", response_model=DocumentOut, status_code=201)
    async def upload_document(
        shipment_id: str,
        session: SessionDep,
        file: Annotated[UploadFile, File()],
        kind: Annotated[DocumentKind, Form()] = "invoice",
    ):
        shipment = session.get(Shipment, shipment_id)
        if shipment is None:
            raise HTTPException(404, "Shipment not found")
        if file.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(415, "Upload a PDF or an image (JPEG, PNG, WebP)")

        settings = get_settings()
        max_bytes = settings.max_upload_mb * 1024 * 1024
        data = await file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
        if not data:
            raise HTTPException(400, "File is empty")
        sha256 = hashlib.sha256(data).hexdigest()
        if settings.demo_mode and sha256 not in sample_fingerprints(settings.samples_dir):
            raise HTTPException(
                403, "This public demo only takes the sample invoices, so no real business data is sent to the AI. "
                     "Pick one of the samples below.",
            )

        document = Document(
            shipment_id=shipment.id,
            kind=kind,
            filename=Path(file.filename or "upload").name,
            content_type=file.content_type,
            size_bytes=len(data),
            storage_path="",
        )
        session.add(document)
        session.flush()  # assigns document.id

        folder = settings.upload_dir / shipment.id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{document.id}{Path(document.filename).suffix.lower()}"
        path.write_bytes(data)
        document.storage_path = str(path)
        session.add(DocumentFingerprint(document_id=document.id, sha256=sha256))
        session.commit()
        return document

    def _saved_result(session: Session, document: Document) -> dict | None:
        """The saved AI results for this sample file, if any: the samples never use the AI quota."""
        settings = get_settings()
        own = session.get(DocumentFingerprint, document.id)
        return saved_demo_results(settings.demo_results).get(own.sha256) if own else None

    def _earlier_copies(session: Session, document: Document) -> list[str]:
        """Ids of earlier uploads of the same file, newest first (demo mode only)."""
        if not get_settings().demo_mode:
            return []
        own = session.get(DocumentFingerprint, document.id)
        if own is None:
            return []
        stmt = (
            select(Document.id)
            .join(DocumentFingerprint, DocumentFingerprint.document_id == Document.id)
            .where(DocumentFingerprint.sha256 == own.sha256, Document.id != document.id)
            .order_by(Document.uploaded_at.desc())
        )
        return list(session.scalars(stmt))

    # --- Extraction -------------------------------------------------------

    def _get_document(session: Session, shipment_id: str, document_id: str) -> Document:
        document = session.get(Document, document_id)
        if document is None or document.shipment_id != shipment_id:
            raise HTTPException(404, "Document not found")
        return document

    @app.post("/shipments/{shipment_id}/manual-invoice", response_model=ManualInvoiceOut, status_code=201)
    def create_manual_invoice(shipment_id: str, body: ManualInvoiceIn, session: SessionDep):
        """Goods typed in by the user: stored like a read invoice, with the user's HS codes as reviewed codes.

        No AI is involved, so this works in the public demo too.
        """
        shipment = session.get(Shipment, shipment_id)
        if shipment is None:
            raise HTTPException(404, "Shipment not found")
        currency = body.currency.strip().upper()
        _exchange_rate(session, currency)  # 422 early if there is no customs rate for it
        codes: dict[int, str] = {}
        for index, line in enumerate(body.line_items):
            if line.hs_code and line.hs_code.strip():
                code = "".join(ch for ch in line.hs_code if ch.isdigit())
                if session.get(TariffLine, code) is None:
                    raise HTTPException(422, f"Line {index + 1}: {line.hs_code} is not a current tariff code")
                codes[index] = code

        items = [
            LineItem(
                description=line.description.strip(), quantity=line.quantity, unit=(line.unit or None),
                unit_price=round(line.total_price / line.quantity, 4) if line.quantity else None,
                total_price=line.total_price,
            )
            for line in body.line_items
        ]
        data = InvoiceExtraction(
            document_type="commercial_invoice", currency=currency,
            incoterm=(body.incoterm or "").strip().upper() or None,
            country_of_origin=(body.country_of_origin or "").strip() or None,
            freight_cost=body.freight_cost, insurance_cost=body.insurance_cost,
            invoice_total=round(sum(line.total_price for line in body.line_items), 2), line_items=items,
        )
        charge_shipment(session, shipment.id)  # one credit, unless a trial or plan runs
        document = Document(
            shipment_id=shipment.id, kind="manual", filename="Typed-in goods", content_type="application/json",
            size_bytes=0, storage_path="",
        )
        session.add(document)
        session.flush()
        extraction = Extraction(document_id=document.id, model="manual", data=data.model_dump(mode="json"))
        session.add(extraction)
        for index, code in codes.items():
            session.add(LineReview(document_id=document.id, item_index=index, hs_code=code, note="entered by you"))
        session.commit()
        return ManualInvoiceOut(document=DocumentOut.model_validate(document),
                                extraction=ExtractionOut.model_validate(extraction))

    @app.post("/shipments/{shipment_id}/documents/{document_id}/extract", response_model=ExtractionOut)
    def extract_document(shipment_id: str, document_id: str, session: SessionDep, extractor: ExtractorDep):
        """Read the document with Claude and store its line items (replaces any earlier extraction)."""
        document = _get_document(session, shipment_id, document_id)
        if document.kind == "manual":
            raise HTTPException(409, "This invoice was typed in: there is no file to read")
        check_can_use(session, shipment_id)
        if saved := _saved_result(session, document):
            extraction = session.get(Extraction, document.id) or Extraction(document_id=document.id)
            extraction.model, extraction.data = saved["extraction"]["model"], saved["extraction"]["data"]
            extraction.created_at = datetime.now(timezone.utc)
            session.add(extraction)
            _adopt_printed_codes(session, document, extraction.data)
            charge_shipment(session, shipment_id)
            session.commit()
            return extraction
        for earlier_id in _earlier_copies(session, document):
            earlier = session.get(Extraction, earlier_id)
            if earlier is not None:  # same sample read before: reuse it
                extraction = session.get(Extraction, document.id) or Extraction(document_id=document.id)
                extraction.model, extraction.data = earlier.model, earlier.data
                extraction.created_at = datetime.now(timezone.utc)
                session.add(extraction)
                _adopt_printed_codes(session, document, extraction.data)
                charge_shipment(session, shipment_id)
                session.commit()
                return extraction
        try:
            result = extractor.extract(Path(document.storage_path), document.content_type)
        except ExtractionError as error:
            raise HTTPException(422, str(error)) from error
        except ProviderError as error:
            raise HTTPException(error.status_code, error.message) from error

        extraction = session.get(Extraction, document.id) or Extraction(document_id=document.id)
        extraction.model = getattr(extractor, "served_by", extractor.model)
        extraction.data = result.model_dump(mode="json")
        extraction.created_at = datetime.now(timezone.utc)
        session.add(extraction)
        _adopt_printed_codes(session, document, extraction.data)
        charge_shipment(session, shipment_id)
        session.commit()
        return extraction

    def _adopt_printed_codes(session: Session, document: Document, data: dict) -> None:
        """Store each printed HS code that names exactly one tariff line as the line's code, so the estimate works
        without the AI. A code the user already chose is kept."""
        def lines_under(prefix: str) -> list[str]:
            return list(session.scalars(
                select(TariffLine.hs_code).where(TariffLine.hs_code.startswith(prefix)).order_by(TariffLine.hs_code)
            ))

        for index, item in enumerate(data.get("line_items", [])):
            match = match_printed_code(item.get("hs_code_on_document"), lines_under)
            if match is None or session.get(LineReview, (document.id, index)) is not None:
                continue
            if match.hs_code is not None:
                code, note = match.hs_code, PRINTED_NOTE
            else:  # several lines fit: take the subheading's "Other" line, marked to check
                rows = session.execute(
                    select(TariffLine.hs_code, TariffLine.description)
                    .where(TariffLine.hs_code.startswith(match.subheading)).order_by(TariffLine.hs_code)
                ).all()
                code, note = other_line(match.printed, [(c, d or "") for c, d in rows]), OTHER_NOTE
                if code is None:
                    continue
            session.add(LineReview(document_id=document.id, item_index=index, hs_code=code, note=note))

    @app.get("/shipments/{shipment_id}/documents/{document_id}/extraction", response_model=ExtractionOut)
    def get_extraction(shipment_id: str, document_id: str, session: SessionDep):
        document = _get_document(session, shipment_id, document_id)
        extraction = session.get(Extraction, document.id)
        if extraction is None:
            raise HTTPException(404, "This document has not been extracted yet")
        return extraction

    # --- HS classification ------------------------------------------------

    @app.post("/classify", response_model=ClassificationResult)
    def classify_description(body: ClassifyRequest, classifier: ClassifierDep):
        """Classify one product description (no shipment needed)."""
        if get_settings().demo_mode:
            raise HTTPException(403, AI_OFF_IN_DEMO)
        if not body.description.strip():
            raise HTTPException(400, "Describe the product")
        try:
            return classifier.classify(body.description, body.context)
        except ClassificationError as error:
            raise HTTPException(422, str(error)) from error
        except ProviderError as error:
            raise HTTPException(error.status_code, error.message) from error

    @app.post(
        "/shipments/{shipment_id}/documents/{document_id}/classify", response_model=list[LineClassificationOut]
    )
    def classify_document(shipment_id: str, document_id: str, session: SessionDep, classifier: ClassifierDep):
        """Classify every extracted line item of the document (replaces earlier classifications)."""
        document = _get_document(session, shipment_id, document_id)
        extraction = session.get(Extraction, document.id)
        if extraction is None:
            raise HTTPException(409, "Extract the document's line items first")
        data = InvoiceExtraction.model_validate(extraction.data)
        if replayed := _replay_classifications(session, document, extraction, len(data.line_items)):
            return replayed
        if get_settings().demo_mode and session.get(DocumentFingerprint, document.id) is None:
            # Typed-in goods are the visitor's own data: never send them to the free AI tier.
            raise HTTPException(403, AI_OFF_IN_DEMO)
        shared = {"country_of_origin": data.country_of_origin, "incoterm": data.incoterm}

        outputs: list[LineClassificationOut] = []
        for index, item in enumerate(data.line_items):
            context = {
                **shared,
                "country_of_origin": item.country_of_origin or data.country_of_origin,
                "quantity": f"{item.quantity:g} {item.unit or ''}".strip() if item.quantity is not None else None,
                "unit_price": f"{item.unit_price:g} {data.currency or ''}".strip() if item.unit_price is not None else None,
                "hs_code_printed_on_invoice": item.hs_code_on_document,
            }
            try:
                result = classifier.classify(item.description, context)
            except ClassificationError as error:
                outputs.append(LineClassificationOut(item_index=index, error=str(error)))
                continue
            except ProviderError as error:
                if not outputs or all(o.error for o in outputs):
                    raise HTTPException(error.status_code, error.message) from error
                outputs.append(LineClassificationOut(item_index=index, error=error.message))
                continue
            row = session.get(LineClassification, (document.id, index)) or LineClassification(
                document_id=document.id, item_index=index
            )
            row.hs_code = result.hs_code
            row.model = result.model
            row.data = result.model_dump(mode="json")
            row.created_at = datetime.now(timezone.utc)
            session.add(row)
            session.commit()
            outputs.append(LineClassificationOut(item_index=index, result=result))
        return outputs

    def _replay_classifications(
        session: Session, document: Document, extraction: Extraction, line_count: int
    ) -> list[LineClassificationOut] | None:
        """Reuse the saved results of a sample, or (demo mode) a complete earlier classification of the same
        sample read the same way."""
        saved = _saved_result(session, document)
        if saved and saved["extraction"]["data"] == extraction.data:
            return _store_classifications(session, document, saved["classifications"])
        for earlier_id in _earlier_copies(session, document):
            earlier = session.get(Extraction, earlier_id)
            if earlier is None or earlier.data != extraction.data:
                continue
            rows = list(session.scalars(select(LineClassification).where(LineClassification.document_id == earlier_id)))
            if len(rows) != line_count:
                continue
            return _store_classifications(session, document, [
                {"item_index": r.item_index, "hs_code": r.hs_code, "model": r.model, "data": r.data} for r in rows
            ])
        return None

    def _store_classifications(session: Session, document: Document, rows: list[dict]) -> list[LineClassificationOut]:
        outputs = []
        for row in sorted(rows, key=lambda r: r["item_index"]):
            index = row["item_index"]
            copy = session.get(LineClassification, (document.id, index)) or LineClassification(
                document_id=document.id, item_index=index
            )
            copy.hs_code, copy.model, copy.data = row["hs_code"], row["model"], row["data"]
            copy.created_at = datetime.now(timezone.utc)
            session.add(copy)
            outputs.append(LineClassificationOut(item_index=index, result=ClassificationResult.model_validate(row["data"])))
        session.commit()
        return outputs

    @app.get(
        "/shipments/{shipment_id}/documents/{document_id}/classifications",
        response_model=list[LineClassificationOut],
    )
    def get_classifications(shipment_id: str, document_id: str, session: SessionDep):
        document = _get_document(session, shipment_id, document_id)
        rows = {
            row.item_index: row
            for row in session.scalars(select(LineClassification).where(LineClassification.document_id == document.id))
        }
        reviews = _reviews(session, document)
        return [
            LineClassificationOut(
                item_index=index,
                result=ClassificationResult.model_validate(rows[index].data) if index in rows else None,
                review=LineReviewOut.model_validate(reviews[index]) if index in reviews else None,
            )
            for index in sorted(set(rows) | set(reviews))
        ]

    # --- Review: the user confirms or corrects HS codes ---------------------

    def _reviews(session: Session, document: Document) -> dict[int, LineReview]:
        return {
            row.item_index: row
            for row in session.scalars(select(LineReview).where(LineReview.document_id == document.id))
        }

    def _effective_codes(session: Session, document: Document) -> dict[int, str]:
        """HS code per line: the user's reviewed code if any, else the AI suggestion."""
        codes = {
            row.item_index: row.hs_code
            for row in session.scalars(
                select(LineClassification).where(LineClassification.document_id == document.id)
            )
        }
        codes.update({index: row.hs_code for index, row in _reviews(session, document).items()})
        return codes

    def _extraction_data(session: Session, document: Document) -> InvoiceExtraction:
        extraction = session.get(Extraction, document.id)
        if extraction is None:
            raise HTTPException(409, "Extract the document's line items first")
        return InvoiceExtraction.model_validate(extraction.data)

    @app.put(
        "/shipments/{shipment_id}/documents/{document_id}/lines/{item_index}/hs-code",
        response_model=LineReviewOut,
    )
    def review_hs_code(shipment_id: str, document_id: str, item_index: int, body: LineReviewIn, session: SessionDep):
        """Confirm or correct a line's HS code. The code must exist in the current tariff."""
        document = _get_document(session, shipment_id, document_id)
        data = _extraction_data(session, document)
        if not 0 <= item_index < len(data.line_items):
            raise HTTPException(404, "Line item not found")
        hs_code = "".join(ch for ch in body.hs_code if ch.isdigit())
        if session.get(TariffLine, hs_code) is None:
            under = session.scalars(
                select(TariffLine.hs_code).where(TariffLine.hs_code.startswith(hs_code[:6])).order_by(TariffLine.hs_code)
            ).all() if len(hs_code) >= 6 else []
            hint = f"; under {hs_code[:4]}.{hs_code[4:6]} pick one of: " + ", ".join(
                f"{c[:4]}.{c[4:6]}.{c[6:]}" for c in under[:8]) if under else ""
            raise HTTPException(422, f"{body.hs_code} is not a current Ethiopian tariff code{hint}")
        review = session.get(LineReview, (document.id, item_index)) or LineReview(
            document_id=document.id, item_index=item_index
        )
        review.hs_code = hs_code
        review.note = body.note
        review.reviewed_at = datetime.now(timezone.utc)
        session.add(review)
        session.commit()
        session.refresh(review)
        return review

    @app.delete("/shipments/{shipment_id}/documents/{document_id}/lines/{item_index}/hs-code", status_code=204)
    def clear_hs_code_review(shipment_id: str, document_id: str, item_index: int, session: SessionDep):
        """Go back to the AI suggestion for this line."""
        document = _get_document(session, shipment_id, document_id)
        review = session.get(LineReview, (document.id, item_index))
        if review is not None:
            session.delete(review)
            session.commit()

    # --- Duty and tax estimate -------------------------------------------

    def _rates_lookup(session: Session):
        def rates_for(hs_code: str) -> Rates | None:
            line = session.get(TariffLine, hs_code)
            if line is None:
                return None
            return Rates(
                duty=line.duty_rate, excise=line.excise_rate, vat=line.vat_rate,
                surtax=line.surtax_rate, withholding=line.withholding_rate,
            )

        return rates_for

    def _exchange_rate(session: Session, currency: str) -> tuple[Decimal, str | None]:
        currency = currency.upper()
        if currency == "ETB":
            return Decimal(1), None
        sources = rate_sources()
        refresh_customs_rates(session, sources.customs if sources else None)  # the day's rate, once a day
        row = session.scalars(
            select(ExchangeRate)
            .where(ExchangeRate.currency == currency, ExchangeRate.rate_date <= ethiopian_today())
            .order_by(ExchangeRate.rate_date.desc())
            .limit(1)
        ).first()
        if row is None:
            raise HTTPException(422, f"No customs exchange rate for {currency}")
        rate = Decimal(str(row.rate_etb)) / Decimal(str(row.per_units or 1))
        return rate, row.rate_date.isoformat()

    def _estimate(session: Session, currency: str, items: list[EstimateItem], **kwargs) -> Estimate:
        rate, rate_date = _exchange_rate(session, currency)
        try:
            result = estimate(items, _rates_lookup(session), currency, rate, rate_date=rate_date, **kwargs)
        except EstimateError as error:
            raise HTTPException(422, str(error)) from error
        if rate_date and rate_sources() and not rate_is_current(date.fromisoformat(rate_date)):
            result.warnings.insert(0, f"The Single Window could not be reached just now, so the customs exchange "
                                      f"rate of {rate_date} was used. Recalculate in a few minutes for the current rate.")
        return result

    @app.post("/estimate", response_model=Estimate)
    def estimate_items(body: EstimateRequest, session: SessionDep):
        """Estimate duties and taxes for items whose HS codes and values are known."""
        return _estimate(
            session, body.currency, body.items,
            freight=body.freight, insurance=body.insurance, incoterm=body.incoterm,
            internal_freight=body.internal_freight, other_costs=body.other_costs, deductions=body.deductions,
        )

    @app.post("/shipments/{shipment_id}/documents/{document_id}/estimate", response_model=Estimate)
    def estimate_document(
        shipment_id: str, document_id: str, session: SessionDep, body: DocumentEstimateRequest | None = None
    ):
        """Estimate duties and taxes from the document's extraction and HS classifications.

        `hs_codes`, `freight`, `insurance` and `incoterm` in the body replace the stored values.
        """
        document = _get_document(session, shipment_id, document_id)
        return _document_estimate(session, document, body or DocumentEstimateRequest())

    def _document_estimate(session: Session, document: Document, body: DocumentEstimateRequest) -> Estimate:
        country = _destination(session, document.shipment_id)
        if country.code != ETHIOPIA:
            raise HTTPException(409, f"This shipment goes to {country.name}: use the world estimate.")
        data = _extraction_data(session, document)
        if not data.currency:
            raise HTTPException(422, "The invoice currency is unknown")
        items, missing = _priced_lines(session, document, data, body)
        if missing:
            raise HTTPException(422, "Missing for the estimate: " + ", ".join(missing))

        def decimal_or_zero(value) -> Decimal:
            return Decimal(str(value)) if value is not None else Decimal(0)

        return _estimate(
            session, data.currency, items,
            freight=body.freight if body.freight is not None else decimal_or_zero(data.freight_cost),
            # Typed insurance is in birr; an amount printed on the invoice is in its currency.
            **({"insurance": body.insurance} if body.insurance is not None
               else {"insurance_foreign": decimal_or_zero(data.insurance_cost)}),
            internal_freight=body.internal_freight or Decimal(0), other_costs=body.other_costs or Decimal(0),
            deductions=body.deductions or Decimal(0),
            incoterm=body.incoterm or data.incoterm,
        )

    def _priced_lines(session: Session, document: Document, data: InvoiceExtraction,
                      body: DocumentEstimateRequest) -> tuple[list[EstimateItem], list[str]]:
        codes = _effective_codes(session, document)
        items, missing = [], []
        for index, item in enumerate(data.line_items):
            hs_code = body.hs_codes.get(index) or codes.get(index)
            value = item.total_price
            if value is None and item.quantity is not None and item.unit_price is not None:
                value = item.quantity * item.unit_price
            if not hs_code or value is None:
                missing.append(f"line {index + 1} ({'HS code' if not hs_code else 'value'})")
                continue
            items.append(EstimateItem(description=item.description, hs_code=hs_code, value=Decimal(str(value))))
        return items, missing

    @app.post("/shipments/{shipment_id}/documents/{document_id}/world-estimate", response_model=WorldEstimate)
    def world_estimate_document(
        shipment_id: str, document_id: str, session: SessionDep, wits: WitsDep,
        body: DocumentEstimateRequest | None = None,
    ):
        """Customs duty for a shipment to a country other than Ethiopia (duty only, from WITS).

        Freight and insurance are in the invoice currency."""
        document = _get_document(session, shipment_id, document_id)
        return _document_world_estimate(session, document, body or DocumentEstimateRequest(), wits)

    def _document_world_estimate(session: Session, document: Document, body: DocumentEstimateRequest,
                                 wits: WitsClient | None) -> WorldEstimate:
        """wits None: use only a tariff already downloaded (no slow download)."""
        country = _destination(session, document.shipment_id)
        if country.code == ETHIOPIA:
            raise HTTPException(409, "This shipment goes to Ethiopia: use the full estimate.")
        data = _extraction_data(session, document)
        if not data.currency:
            raise HTTPException(422, "The invoice currency is unknown")
        items, missing = _priced_lines(session, document, data, body)
        if missing:
            raise HTTPException(422, "Missing for the estimate: " + ", ".join(missing))
        year, rates = world_rates(session, wits, country)

        def decimal_or_zero(value) -> Decimal:
            return Decimal(str(value)) if value is not None else Decimal(0)

        return with_local_currency(world_estimate(
            country, [(item.description, item.hs_code, item.value) for item in items], rates.get, data.currency,
            tariff_year=year,
            freight=body.freight if body.freight is not None else decimal_or_zero(data.freight_cost),
            insurance=body.insurance if body.insurance is not None else decimal_or_zero(data.insurance_cost),
            incoterm=body.incoterm or data.incoterm,
            vat=vat_for(country.code), vat_source=vat_table()[1:],
        ), country, rate_sources())

    # --- Document and permit checklist ------------------------------------

    @app.post("/checklist", response_model=Checklist)
    def checklist_for_lines(body: ChecklistRequest):
        """Documents and permits for goods described by HS code and description."""
        lines = [ChecklistLine(i, line.description, line.hs_code) for i, line in enumerate(body.lines)]
        return get_checklist_builder().build(lines, origin=body.origin, incoterm=body.incoterm)

    @app.post("/shipments/{shipment_id}/documents/{document_id}/checklist", response_model=Checklist)
    def checklist_for_document(
        shipment_id: str, document_id: str, session: SessionDep, body: DocumentChecklistRequest | None = None
    ):
        """Documents and permits for the document's line items, using the suggested HS codes."""
        document = _get_document(session, shipment_id, document_id)
        return _document_checklist(session, document, body or DocumentChecklistRequest())

    def _document_checklist(session: Session, document: Document, body: DocumentChecklistRequest) -> Checklist:
        data = _extraction_data(session, document)
        codes = _effective_codes(session, document)
        lines = [
            ChecklistLine(index, item.description, body.hs_codes.get(index) or codes.get(index))
            for index, item in enumerate(data.line_items)
        ]
        origin = body.origin or data.country_of_origin or data.seller.country
        country = _destination(session, document.shipment_id)
        return get_checklist_builder().build(lines, origin=origin, incoterm=body.incoterm or data.incoterm,
                                             destination=None if country.code == ETHIOPIA else country.name)

    # --- shipping process ----------------------------------------------------

    def cost_overrides(
        freight: Annotated[Decimal | None, Query(ge=0)] = None,
        insurance: Annotated[Decimal | None, Query(ge=0)] = None,
        incoterm: Annotated[str | None, Query(max_length=10)] = None,
        internal_freight: Annotated[Decimal | None, Query(ge=0)] = None,
        other_costs: Annotated[Decimal | None, Query(ge=0)] = None,
        deductions: Annotated[Decimal | None, Query(ge=0)] = None,
    ) -> DocumentEstimateRequest:
        """Freight, insurance, other costs and Incoterm typed by the user, as for the estimate."""
        return DocumentEstimateRequest(freight=freight, insurance=insurance, incoterm=incoterm or None,
                                       internal_freight=internal_freight, other_costs=other_costs,
                                       deductions=deductions)

    CostsDep = Annotated[DocumentEstimateRequest, Depends(cost_overrides)]

    def _document_process(session: Session, document: Document, costs: DocumentEstimateRequest) -> Process:
        data = _extraction_data(session, document)
        stored = session.get(ShipmentProcess, document.shipment_id)
        mode = stored.mode if stored else (data.transport_mode or "sea")  # the user's choice, else the invoice's
        incoterm = costs.incoterm or data.incoterm
        checklist = (_document_checklist(session, document, DocumentChecklistRequest(incoterm=incoterm))
                     if _effective_codes(session, document) else None)
        country = _destination(session, document.shipment_id)
        total, currency = None, "ETB"
        try:
            if country.code == ETHIOPIA:
                total = _document_estimate(session, document, costs).total_payable
            else:  # only from a tariff already downloaded: a page load must not wait for WITS
                world = _document_world_estimate(session, document, costs, None)
                total, currency = world.total, world.currency
        except HTTPException:
            total = None
        stages = session.scalars(select(ShipmentStage).where(ShipmentStage.shipment_id == document.shipment_id))
        process = build_process(
            mode, incoterm=incoterm, checklist=checklist, total_to_pay=total, currency=currency,
            destination=None if country.code == ETHIOPIA else country.name,
            progress={stage.stage_id: (stage.done_on, stage.note) for stage in stages},
        )
        process.tracking = _tracking_list(session, document.shipment_id)
        process.live_tracking = get_live_client() is not None
        return process

    def _tracking_list(session: Session, shipment_id: str) -> list[TrackedNumber]:
        tracked = session.scalars(select(ShipmentTracking).where(ShipmentTracking.shipment_id == shipment_id)
                                  .order_by(ShipmentTracking.added_at))
        live = {row.number: row for row in session.scalars(
            select(LiveTracking).where(LiveTracking.shipment_id == shipment_id))}
        return [_tracked_number(row, live.get(row.number)) for row in tracked]

    def _tracked_number(row: ShipmentTracking, live: LiveTracking | None = None) -> TrackedNumber:
        carrier = CARRIERS.get(row.carrier_id or "")
        status = None
        if live is not None and (live.data or live.error):
            status = LiveStatus.model_validate(live.data) if live.data else LiveStatus(
                status="NEW", status_label="Not tracked live yet")
            status.checked_at, status.error = live.checked_at, live.error
        return TrackedNumber(
            number=row.number, kind=row.kind, kind_label=KIND_LABELS[row.kind],
            carrier_id=carrier and carrier.id, carrier_name=carrier and carrier.name,
            carrier_mode=carrier and carrier.mode, carrier_url=carrier and carrier.url, live=status,
        )

    # --- live tracking (ShipsGo) -------------------------------------------------------------

    def _live_trackable(row: ShipmentTracking) -> bool:
        """Worth a credit: an air waybill or container, or a bill of lading whose shipping line is known."""
        return row.kind != "bill_of_lading" or row.carrier_id in OCEAN_SCAC

    def _register_live(session: Session, client: ShipsGoClient, row: ShipmentTracking) -> LiveTracking | None:
        """Register the number with the provider once (one credit), within the daily and per-shipment limits."""
        live = session.get(LiveTracking, (row.shipment_id, row.number))
        if live is not None and (live.provider_id or not live.retry):
            return live
        if not _live_trackable(row):
            return live
        if live is None:
            per_shipment = session.scalar(select(func.count()).select_from(LiveTracking).where(
                LiveTracking.shipment_id == row.shipment_id, LiveTracking.provider_id.is_not(None)))
            if per_shipment >= 3:
                return None
            live = LiveTracking(shipment_id=row.shipment_id, number=row.number, provider=PROVIDER)
            session.add(live)
        midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today = session.scalar(select(func.count()).select_from(LiveTracking).where(
            LiveTracking.registered_at >= midnight))
        if today >= get_settings().live_tracking_daily_limit:
            live.error = "Live tracking has reached today's limit. It will start tomorrow."
            return live
        try:
            live.provider_id = client.register(row.kind, row.number, row.carrier_id)
            live.registered_at, live.error, live.retry = datetime.now(timezone.utc), None, True
        except LiveTrackingError as error:
            live.error, live.retry = error.message, error.retry
        return live

    def _refresh_live(session: Session, client: ShipsGoClient, row: ShipmentTracking, live: LiveTracking,
                      *, force: bool = False) -> None:
        """Read the latest status (free) when the last read is stale, and tick off the stages it shows done."""
        if not live.provider_id:
            return
        stale_after = timedelta(hours=get_settings().live_tracking_refresh_hours)
        checked = live.checked_at.replace(tzinfo=live.checked_at.tzinfo or timezone.utc) if live.checked_at else None
        if not force and checked and datetime.now(timezone.utc) - checked < stale_after:
            return
        try:
            status = client.status(row.kind, live.provider_id, row.number)
        except LiveTrackingError as error:
            live.error = error.message
            return
        live.data, live.error = status.model_dump(mode="json"), None
        live.checked_at = datetime.now(timezone.utc)
        for stage_id, (when, note) in stages_reached(row.kind, status).items():
            if session.get(ShipmentStage, (row.shipment_id, stage_id)) is None:  # never overwrite the user's own
                session.add(ShipmentStage(shipment_id=row.shipment_id, stage_id=stage_id,
                                          done_on=when.date(), note=note))

    @app.post("/shipments/{shipment_id}/documents/{document_id}/process/tracking/refresh", response_model=Process)
    def refresh_live_tracking(shipment_id: str, document_id: str, session: SessionDep, costs: CostsDep,
                              client: LiveClientDep, force: bool = False):
        """Update the live status of this shipment's tracking numbers (read again only when stale, unless forced)."""
        document = _get_document(session, shipment_id, document_id)
        _refresh_all(session, client, shipment_id, force)
        return _document_process(session, document, costs)

    def _refresh_all(session: Session, client: ShipsGoClient | None, shipment_id: str, force: bool) -> None:
        if client is None:
            return
        rows = session.scalars(select(ShipmentTracking).where(ShipmentTracking.shipment_id == shipment_id))
        for row in rows:
            live = _register_live(session, client, row)
            if live is not None:
                _refresh_live(session, client, row, live, force=force)
        session.commit()

    @app.get("/tracking/carriers")
    def tracking_carriers() -> list[dict]:
        """Carriers ClearPath can link to, for the user to pick when a number does not name its carrier."""
        return [{"id": c.id, "name": c.name, "mode": c.mode} for c in CARRIERS.values()]

    @app.post("/shipments/{shipment_id}/documents/{document_id}/process/tracking", response_model=Process)
    def add_tracking_number(
        shipment_id: str, document_id: str, body: TrackingIn, session: SessionDep, costs: CostsDep,
        client: LiveClientDep,
    ):
        """Save a tracking number from the carrier. It is checked and its carrier recognised where possible;
        adding the same number again updates its carrier."""
        document = _get_document(session, shipment_id, document_id)
        _add_number(session, client, shipment_id, body)
        return _document_process(session, document, costs)

    def _add_number(session: Session, client: ShipsGoClient | None, shipment_id: str, body: TrackingIn) -> None:
        try:
            found = identify(body.number, body.carrier or None)
        except TrackingError as error:
            raise HTTPException(422, str(error)) from error
        row = session.get(ShipmentTracking, (shipment_id, found.number))
        if row is None:
            count = session.scalar(select(func.count()).select_from(ShipmentTracking)
                                   .where(ShipmentTracking.shipment_id == shipment_id))
            if count >= 20:
                raise HTTPException(409, "A shipment can have at most 20 tracking numbers")
            row = ShipmentTracking(shipment_id=shipment_id, number=found.number, kind=found.kind)
            session.add(row)
        row.carrier_id = found.carrier.id if found.carrier else None
        session.commit()
        if client is not None:
            live = _register_live(session, client, row)
            if live is not None:
                _refresh_live(session, client, row, live, force=True)
            session.commit()

    @app.delete("/shipments/{shipment_id}/documents/{document_id}/process/tracking/{number}", response_model=Process)
    def remove_tracking_number(shipment_id: str, document_id: str, number: str, session: SessionDep, costs: CostsDep):
        document = _get_document(session, shipment_id, document_id)
        _remove_number(session, shipment_id, number)
        return _document_process(session, document, costs)

    def _remove_number(session: Session, shipment_id: str, number: str) -> None:
        row = session.get(ShipmentTracking, (shipment_id, number))
        if row is not None:
            session.delete(row)
            live = session.get(LiveTracking, (shipment_id, number))
            if live is not None:  # the provider keeps it (the credit is spent); ClearPath stops showing it
                session.delete(live)
            session.commit()

    # --- tracking on its own (the Track shipment page: numbers without an invoice) --------------

    def _tracking_out(session: Session, shipment_id: str, client: ShipsGoClient | None) -> TrackingOut:
        return TrackingOut(tracking=_tracking_list(session, shipment_id), live_tracking=client is not None)

    def _get_shipment(session: Session, shipment_id: str) -> Shipment:
        shipment = session.get(Shipment, shipment_id)
        if shipment is None:
            raise HTTPException(404, "Shipment not found")
        return shipment

    @app.get("/shipments/{shipment_id}/tracking", response_model=TrackingOut)
    def get_tracking(shipment_id: str, session: SessionDep, client: LiveClientDep):
        """The shipment's tracking numbers and their live status, without needing an invoice."""
        _get_shipment(session, shipment_id)
        return _tracking_out(session, shipment_id, client)

    @app.post("/shipments/{shipment_id}/tracking", response_model=TrackingOut)
    def add_shipment_tracking(shipment_id: str, body: TrackingIn, session: SessionDep, client: LiveClientDep):
        _get_shipment(session, shipment_id)
        _add_number(session, client, shipment_id, body)
        return _tracking_out(session, shipment_id, client)

    @app.post("/shipments/{shipment_id}/tracking/refresh", response_model=TrackingOut)
    def refresh_shipment_tracking(shipment_id: str, session: SessionDep, client: LiveClientDep, force: bool = False):
        _get_shipment(session, shipment_id)
        _refresh_all(session, client, shipment_id, force)
        return _tracking_out(session, shipment_id, client)

    @app.delete("/shipments/{shipment_id}/tracking/{number}", response_model=TrackingOut)
    def remove_shipment_tracking(shipment_id: str, number: str, session: SessionDep, client: LiveClientDep):
        _get_shipment(session, shipment_id)
        _remove_number(session, shipment_id, number)
        return _tracking_out(session, shipment_id, client)

    @app.get("/shipments/{shipment_id}/documents/{document_id}/process", response_model=Process)
    def get_process(shipment_id: str, document_id: str, session: SessionDep, costs: CostsDep):
        """The shipping and clearance stages for this shipment, with the progress ticked off so far.

        Optional freight, insurance and incoterm query values work as in the estimate.
        """
        return _document_process(session, _get_document(session, shipment_id, document_id), costs)

    @app.put("/shipments/{shipment_id}/documents/{document_id}/process", response_model=Process)
    def set_process_mode(
        shipment_id: str, document_id: str, body: ProcessModeIn, session: SessionDep, costs: CostsDep
    ):
        """Choose how the goods travel: sea (through Djibouti), air (to Bole) or road."""
        document = _get_document(session, shipment_id, document_id)
        stored = session.get(ShipmentProcess, shipment_id)
        if stored is None:
            session.add(ShipmentProcess(shipment_id=shipment_id, mode=body.mode))
        else:
            stored.mode, stored.updated_at = body.mode, datetime.now(timezone.utc)
        session.commit()
        return _document_process(session, document, costs)

    @app.put("/shipments/{shipment_id}/documents/{document_id}/process/stages/{stage_id}", response_model=Process)
    def mark_stage_done(
        shipment_id: str, document_id: str, stage_id: str, session: SessionDep, costs: CostsDep,
        body: StageDoneIn | None = None,
    ):
        """Tick a stage off, with the date it was done and an optional note."""
        body = body or StageDoneIn()
        document = _get_document(session, shipment_id, document_id)
        if stage_id not in {stage.id for stage in _document_process(session, document, costs).stages}:
            raise HTTPException(404, f"No stage '{stage_id}' in this shipment's process")
        today = datetime.now(timezone(timedelta(hours=3))).date()
        stage = session.get(ShipmentStage, (shipment_id, stage_id))
        if stage is None:
            stage = ShipmentStage(shipment_id=shipment_id, stage_id=stage_id)
            session.add(stage)
        stage.done_on, stage.note = body.done_on or today, body.note
        stage.updated_at = datetime.now(timezone.utc)
        session.commit()
        return _document_process(session, document, costs)

    @app.delete("/shipments/{shipment_id}/documents/{document_id}/process/stages/{stage_id}", response_model=Process)
    def undo_stage(shipment_id: str, document_id: str, stage_id: str, session: SessionDep, costs: CostsDep):
        document = _get_document(session, shipment_id, document_id)
        stage = session.get(ShipmentStage, (shipment_id, stage_id))
        if stage is not None:
            session.delete(stage)
            session.commit()
        return _document_process(session, document, costs)

    # --- PDF report ----------------------------------------------------------

    @app.post("/shipments/{shipment_id}/documents/{document_id}/report")
    def document_report(
        shipment_id: str, document_id: str, session: SessionDep, wits: WitsDep,
        body: DocumentEstimateRequest | None = None,
    ) -> Response:
        """PDF report: invoice, HS codes, duty and tax estimate, documents and permits.

        The body takes the same freight, insurance and Incoterm values as the estimate.
        """
        body = body or DocumentEstimateRequest()
        document = _get_document(session, shipment_id, document_id)
        data = _extraction_data(session, document)

        codes: dict[int, LineCode] = {}
        for row in session.scalars(select(LineClassification).where(LineClassification.document_id == document.id)):
            result = ClassificationResult.model_validate(row.data)
            codes[row.item_index] = LineCode(
                row.hs_code, f"AI, {result.confidence} confidence", result.tariff_description, tuple(result.questions)
            )
        for index, review in _reviews(session, document).items():
            suggested = codes.get(index)
            changed = suggested is not None and suggested.hs_code != review.hs_code
            label = "entered by you" if document.kind == "manual" else "reviewed (changed)" if changed else "reviewed"
            codes[index] = LineCode(review.hs_code, label)

        country = _destination(session, document.shipment_id)
        estimate_result, world_result, estimate_error = None, None, None
        try:
            if country.code == ETHIOPIA:
                estimate_result = _document_estimate(session, document, body)
            else:
                world_result = _document_world_estimate(session, document, body, wits)
        except HTTPException as error:
            estimate_error = str(error.detail)
        checklist = _document_checklist(session, document, DocumentChecklistRequest(incoterm=body.incoterm))

        pdf = build_report(
            filename=document.filename,
            reference=document.shipment.reference if document.shipment else None,
            data=data,
            codes=codes,
            estimate=estimate_result,
            estimate_error=estimate_error,
            checklist=checklist,
            generated_at=datetime.now(timezone.utc),
            process=_document_process(session, document, body),
            typed_in=document.kind == "manual",
            world=world_result,
            destination=None if country.code == ETHIOPIA else country.name,
        )
        stem = Path(document.filename).stem or "invoice"
        return Response(
            pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="clearpath-{stem}.pdf"'},
        )

    return app


app = create_app()
