"""Extract structured line items from an uploaded invoice with Claude.

Claude reads the document (PDF or image) and returns JSON that matches `InvoiceExtraction`.
Arithmetic checks are done afterwards in plain Python, never by the model.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = """\
You read trade documents for imports into Ethiopia (commercial invoices, proforma invoices, \
packing lists) and transcribe them into structured data for a customs duty estimate.

Rules:
- Transcribe what the document says. Never invent values: use null when a field is absent or illegible.
- Keep each product's description complete, including model numbers, materials and specifications. \
These descriptions are later used to choose HS codes, so detail matters.
- One line item per product row. Do not merge rows, and skip subtotal, discount and tax rows \
(note discounts in warnings).
- Numbers are plain numbers without thousands separators or currency symbols.
- Currency is the ISO 4217 code (USD, EUR, CNY, AED, ...). Incoterm is the 3-letter code (FOB, CIF, EXW, ...).
- Freight and insurance: fill them only when the document states them separately.
- Weights are in kilograms; convert if the document uses another unit and say so in warnings.
- Add a warning for anything a customs officer would question: unreadable parts, missing currency \
or incoterm, totals that look inconsistent, used or refurbished goods, vague descriptions.
"""


class Party(BaseModel):
    name: str | None = None
    country: str | None = None


class LineItem(BaseModel):
    description: str = Field(description="Full product description as written, with model/spec details")
    quantity: float | None = None
    unit: str | None = Field(default=None, description="Unit of quantity, e.g. pcs, kg, set, carton")
    unit_price: float | None = None
    total_price: float | None = None
    hs_code_on_document: str | None = Field(default=None, description="HS code only if printed on the document")
    country_of_origin: str | None = None
    net_weight_kg: float | None = None
    gross_weight_kg: float | None = None


class InvoiceExtraction(BaseModel):
    document_type: Literal["commercial_invoice", "proforma_invoice", "packing_list", "other"]
    invoice_number: str | None = None
    invoice_date: str | None = Field(default=None, description="As YYYY-MM-DD when the date is unambiguous")
    seller: Party = Field(default_factory=Party)
    buyer: Party = Field(default_factory=Party)
    currency: str | None = None
    incoterm: str | None = None
    country_of_origin: str | None = None
    freight_cost: float | None = None
    insurance_cost: float | None = None
    invoice_total: float | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ExtractionError(Exception):
    """The document could not be extracted (refusal, truncated output, unreadable file)."""


SUPPORTED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def document_block(path: Path, content_type: str) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
    if content_type == "application/pdf":
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": data}}
    if content_type in SUPPORTED_IMAGE_TYPES:
        return {"type": "image", "source": {"type": "base64", "media_type": content_type, "data": data}}
    raise ExtractionError(f"Unsupported file type: {content_type}")


def check_totals(extraction: InvoiceExtraction, tolerance: float = 0.01) -> list[str]:
    """Arithmetic checks done in code, so the numbers can be trusted or flagged."""
    warnings: list[str] = []
    for index, item in enumerate(extraction.line_items, start=1):
        if item.quantity is not None and item.unit_price is not None and item.total_price is not None:
            expected = item.quantity * item.unit_price
            if abs(expected - item.total_price) > max(tolerance * abs(item.total_price), 0.01):
                warnings.append(
                    f"Line {index}: quantity × unit price = {expected:,.2f}, "
                    f"but the line total is {item.total_price:,.2f}."
                )
    totals = [item.total_price for item in extraction.line_items]
    if extraction.invoice_total is not None and totals and all(t is not None for t in totals):
        line_sum = sum(totals)  # type: ignore[arg-type]
        extras = (extraction.freight_cost or 0) + (extraction.insurance_cost or 0)
        if not any(
            abs(candidate - extraction.invoice_total) <= max(tolerance * abs(extraction.invoice_total), 0.01)
            for candidate in (line_sum, line_sum + extras)
        ):
            warnings.append(
                f"Line totals add up to {line_sum:,.2f}, but the invoice total is {extraction.invoice_total:,.2f}."
            )
    return warnings


class InvoiceExtractor:
    def __init__(self, client: anthropic.Anthropic, model: str = MODEL, effort: str = "medium"):
        self.client = client
        self.model = model
        self.effort = effort

    def extract(self, path: Path, content_type: str) -> InvoiceExtraction:
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            output_config={"effort": self.effort},
            output_format=InvoiceExtraction,
            messages=[
                {
                    "role": "user",
                    "content": [
                        document_block(path, content_type),
                        {"type": "text", "text": "Extract this document."},
                    ],
                }
            ],
        )
        if response.stop_reason == "refusal":
            raise ExtractionError("The model declined to read this document.")
        if response.stop_reason == "max_tokens":
            raise ExtractionError("The document is too long to extract in one pass.")
        extraction = response.parsed_output
        if extraction is None:
            raise ExtractionError("The model did not return structured data.")
        extraction.warnings.extend(check_totals(extraction))
        return extraction
