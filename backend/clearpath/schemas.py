from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from clearpath.classification import ClassificationResult
from clearpath.extraction import InvoiceExtraction

DocumentKind = Literal["invoice", "packing_list", "bill_of_lading", "other"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TariffLineOut(ORMModel):
    hs_code: str
    description: str
    unit: str | None
    duty_rate: float
    excise_rate: float
    vat_rate: float
    surtax_rate: float
    withholding_rate: float


class HsHeadingOut(ORMModel):
    code: str
    title: str
    level: int


class ExchangeRateOut(ORMModel):
    rate_date: date
    currency: str
    name: str
    rate_etb: float
    per_units: float


class ShipmentCreate(BaseModel):
    reference: str | None = None


class DocumentOut(ORMModel):
    id: str
    kind: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime


class ShipmentOut(ORMModel):
    id: str
    reference: str | None
    status: str
    created_at: datetime
    documents: list[DocumentOut] = []


class ExtractionOut(ORMModel):
    document_id: str
    model: str
    data: InvoiceExtraction
    created_at: datetime


class ClassifyRequest(BaseModel):
    description: str
    context: dict[str, str | float | None] | None = None


class LineClassificationOut(BaseModel):
    item_index: int
    result: ClassificationResult | None = None
    error: str | None = None
