from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from clearpath.classification import ClassificationResult
from clearpath.duty import EstimateItem
from clearpath.extraction import InvoiceExtraction
from clearpath.process import TrackedNumber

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
    destination: str = Field(default="ET", min_length=2, max_length=2, description="ISO code of the importing country")


class DestinationIn(BaseModel):
    country: str = Field(min_length=2, max_length=2, description="ISO code of the importing country")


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
    destination: str = "ET"
    documents: list[DocumentOut] = []


class ExtractionOut(ORMModel):
    document_id: str
    model: str
    data: InvoiceExtraction
    created_at: datetime


class ClassifyRequest(BaseModel):
    description: str
    context: dict[str, str | float | None] | None = None


class LineReviewIn(BaseModel):
    hs_code: str
    note: str | None = None


class LineReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_index: int
    hs_code: str
    note: str | None = None
    reviewed_at: datetime


class LineClassificationOut(BaseModel):
    item_index: int
    result: ClassificationResult | None = None
    error: str | None = None
    review: LineReviewOut | None = None


class EstimateRequest(BaseModel):
    currency: str = Field(min_length=3, max_length=3)
    items: list[EstimateItem]
    incoterm: str | None = None
    freight: Decimal = Field(default=Decimal(0), ge=0)
    internal_freight: Decimal = Field(default=Decimal(0), ge=0)
    other_costs: Decimal = Field(default=Decimal(0), ge=0)
    deductions: Decimal = Field(default=Decimal(0), ge=0)
    insurance: Decimal = Field(default=Decimal(0), ge=0, description="Birr")


class DocumentEstimateRequest(BaseModel):
    """Values to use instead of what was extracted or classified (all optional)."""

    freight: Decimal | None = Field(default=None, ge=0, description="External freight")
    internal_freight: Decimal | None = Field(default=None, ge=0, description="In the invoice currency")
    other_costs: Decimal | None = Field(default=None, ge=0, description="In the invoice currency")
    deductions: Decimal | None = Field(default=None, ge=0, description="In the invoice currency")
    insurance: Decimal | None = Field(default=None, ge=0, description="Birr; empty: the invoice's, converted")
    incoterm: str | None = None
    hs_codes: dict[int, str] = Field(default_factory=dict, description="Line index -> HS code")


class ChecklistLineIn(BaseModel):
    description: str
    hs_code: str | None = None


class ChecklistRequest(BaseModel):
    lines: list[ChecklistLineIn]
    origin: str | None = None
    incoterm: str | None = None


class DocumentChecklistRequest(BaseModel):
    """Values to use instead of what was extracted or classified (all optional)."""

    origin: str | None = None
    incoterm: str | None = None
    hs_codes: dict[int, str] = Field(default_factory=dict, description="Line index -> HS code")


class ProcessModeIn(BaseModel):
    mode: Literal["sea", "air", "road"]


class TrackingIn(BaseModel):
    number: str = Field(min_length=6, max_length=40, description="Air waybill, container or bill of lading number")
    carrier: str | None = Field(default=None, max_length=30, description="Carrier id from GET /tracking/carriers")


class TrackingOut(BaseModel):
    """Tracking numbers on their own, for the Track shipment page."""

    tracking: list[TrackedNumber]
    live_tracking: bool = False


class StageDoneIn(BaseModel):
    done_on: date | None = Field(default=None, description="Defaults to today (Ethiopian time)")
    note: str | None = Field(default=None, max_length=500)


class ManualLineIn(BaseModel):
    description: str = Field(min_length=2, max_length=500)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=20)
    total_price: float = Field(gt=0, description="Value of the line in the invoice currency")
    hs_code: str | None = Field(default=None, description="8-digit tariff code, if known")


class ManualInvoiceIn(BaseModel):
    """Goods typed in by the user instead of read from an invoice file (no AI involved)."""

    currency: str = Field(min_length=3, max_length=3)
    incoterm: str | None = Field(default=None, max_length=10)
    country_of_origin: str | None = Field(default=None, max_length=100)
    freight_cost: float | None = Field(default=None, ge=0)
    insurance_cost: float | None = Field(default=None, ge=0)
    line_items: list[ManualLineIn] = Field(min_length=1, max_length=50)


class ManualInvoiceOut(BaseModel):
    document: DocumentOut
    extraction: ExtractionOut
