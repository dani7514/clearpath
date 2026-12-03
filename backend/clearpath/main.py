from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from clearpath.config import get_settings
from clearpath.db import get_session, init_db
from clearpath.models import Document, ExchangeRate, HsHeading, Shipment, TariffLine
from clearpath.schemas import (
    DocumentKind,
    DocumentOut,
    ExchangeRateOut,
    HsHeadingOut,
    ShipmentCreate,
    ShipmentOut,
    TariffLineOut,
)

ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}

SessionDep = Annotated[Session, Depends(get_session)]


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

    return app


app = create_app()
