from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import anthropic

from clearpath.config import get_settings
from clearpath.db import get_session, init_db
from clearpath.extraction import ExtractionError, InvoiceExtractor
from clearpath.models import Document, ExchangeRate, Extraction, HsHeading, Shipment, TariffLine
from clearpath.schemas import (
    DocumentKind,
    DocumentOut,
    ExchangeRateOut,
    ExtractionOut,
    HsHeadingOut,
    ShipmentCreate,
    ShipmentOut,
    TariffLineOut,
)

ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}

SessionDep = Annotated[Session, Depends(get_session)]


def get_extractor() -> InvoiceExtractor:
    settings = get_settings()
    if settings.anthropic_api_key is None:
        raise HTTPException(503, "Extraction is not configured: set ANTHROPIC_API_KEY in backend/.env")
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())
    return InvoiceExtractor(client, model=settings.extraction_model, effort=settings.extraction_effort)


ExtractorDep = Annotated[InvoiceExtractor, Depends(get_extractor)]


def _api_message(error: anthropic.APIStatusError) -> str:
    body = error.body if isinstance(error.body, dict) else {}
    detail = body.get("error", {}) if isinstance(body.get("error"), dict) else {}
    return str(detail.get("message") or error.message)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


def create_app(*, run_startup: bool = True) -> FastAPI:
    app = FastAPI(title="ClearPath API", version="0.1.0", lifespan=lifespan if run_startup else None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    # --- Reference data -------------------------------------------------

    @app.get("/tariff/search", response_model=list[TariffLineOut])
    def search_tariff(
        session: SessionDep,
        q: Annotated[str, Query(min_length=2, description="HS code prefix or words in the description")],
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ):
        q = q.strip()
        if q.replace(".", "").isdigit():
            condition = TariffLine.hs_code.startswith(q.replace(".", ""))
        else:
            words = [w for w in q.lower().split() if w]
            condition = or_(*(func.lower(TariffLine.description).contains(w) for w in words))
        stmt = select(TariffLine).where(condition).order_by(TariffLine.hs_code).limit(limit)
        return session.scalars(stmt).all()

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

    @app.post("/shipments", response_model=ShipmentOut, status_code=201)
    def create_shipment(body: ShipmentCreate, session: SessionDep):
        shipment = Shipment(reference=body.reference)
        session.add(shipment)
        session.commit()
        session.refresh(shipment)
        return shipment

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
        session.commit()
        return document

    # --- Extraction -------------------------------------------------------

    def _get_document(session: Session, shipment_id: str, document_id: str) -> Document:
        document = session.get(Document, document_id)
        if document is None or document.shipment_id != shipment_id:
            raise HTTPException(404, "Document not found")
        return document

    @app.post("/shipments/{shipment_id}/documents/{document_id}/extract", response_model=ExtractionOut)
    def extract_document(shipment_id: str, document_id: str, session: SessionDep, extractor: ExtractorDep):
        """Read the document with Claude and store its line items (replaces any earlier extraction)."""
        document = _get_document(session, shipment_id, document_id)
        try:
            result = extractor.extract(Path(document.storage_path), document.content_type)
        except ExtractionError as error:
            raise HTTPException(422, str(error)) from error
        except anthropic.RateLimitError as error:
            raise HTTPException(429, "The AI service is busy. Try again in a minute.") from error
        except anthropic.AuthenticationError as error:
            raise HTTPException(503, "The Anthropic API key is invalid.") from error
        except anthropic.BadRequestError as error:
            # e.g. "Your credit balance is too low..." — show the API's own explanation.
            raise HTTPException(502, f"The AI service rejected the request: {_api_message(error)}") from error
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as error:
            raise HTTPException(502, "The AI service could not be reached. Try again.") from error

        extraction = session.get(Extraction, document.id) or Extraction(document_id=document.id)
        extraction.model = extractor.model
        extraction.data = result.model_dump(mode="json")
        extraction.created_at = datetime.now(timezone.utc)
        session.add(extraction)
        session.commit()
        return extraction

    @app.get("/shipments/{shipment_id}/documents/{document_id}/extraction", response_model=ExtractionOut)
    def get_extraction(shipment_id: str, document_id: str, session: SessionDep):
        document = _get_document(session, shipment_id, document_id)
        extraction = session.get(Extraction, document.id)
        if extraction is None:
            raise HTTPException(404, "This document has not been extracted yet")
        return extraction

    return app


app = create_app()
