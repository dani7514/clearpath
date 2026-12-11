"""Extract structured line items from an uploaded invoice with an AI model.

The model reads the document (PDF or image) and returns JSON that matches `InvoiceExtraction`.
Arithmetic checks are done afterwards in plain Python, never by the model.

Providers:
  * Claude (`ClaudeInvoiceExtractor`): the default, used for real documents.
  * Gemini (`GeminiInvoiceExtractor`): Google's free tier, for testing with sample documents only.
"""

from __future__ import annotations

import base64
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import anthropic
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, Field, ValidationError

MODEL = "claude-opus-5-5"
GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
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
- Transport mode: air, sea or road only when the document shows it (an airport or seaport of loading or \
destination, "by air", "by sea", a vessel or flight); otherwise leave it empty.
- Weights are in kilograms; convert if the document uses another unit and say so in warnings.
- Add a warning for anything a customs officer would question: unreadable parts, missing currency \
or incoterm, used or refurbished goods, vague descriptions.
- Do not check arithmetic or compare totals; that is done separately in code.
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
    transport_mode: Literal["sea", "air", "road"] | None = Field(
        default=None, description="How the goods travel, only when the document shows it (ports, airports, vessel, flight)")
    line_items: list[LineItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ExtractionError(Exception):
    """The document could not be extracted (refusal, truncated output, unreadable file)."""


class ProviderError(Exception):
    """The AI service failed or rejected the request; `status_code` is the HTTP status to return."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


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


def _anthropic_message(error: anthropic.APIStatusError) -> str:
    body = error.body if isinstance(error.body, dict) else {}
    detail = body.get("error") if isinstance(body.get("error"), dict) else {}
    return str(detail.get("message") or error.message)


class ClaudeInvoiceExtractor:
    def __init__(self, client: anthropic.Anthropic, model: str = MODEL, effort: str = "medium"):
        self.client = client
        self.model = model
        self.effort = effort

    def extract(self, path: Path, content_type: str) -> InvoiceExtraction:
        block = document_block(path, content_type)
        try:
            response = self._call(block)
        except anthropic.RateLimitError as error:
            raise ProviderError(429, "The AI service is busy. Try again in a minute.") from error
        except anthropic.AuthenticationError as error:
            raise ProviderError(503, "The Anthropic API key is invalid.") from error
        except anthropic.BadRequestError as error:
            # e.g. "Your credit balance is too low..." — pass on the API's own explanation.
            raise ProviderError(502, f"The AI service rejected the request: {_anthropic_message(error)}") from error
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as error:
            raise ProviderError(502, "The AI service could not be reached. Try again.") from error

        if response.stop_reason == "refusal":
            raise ExtractionError("The model declined to read this document.")
        if response.stop_reason == "max_tokens":
            raise ExtractionError("The document is too long to extract in one pass.")
        extraction = response.parsed_output
        if extraction is None:
            raise ExtractionError("The model did not return structured data.")
        extraction.warnings.extend(check_totals(extraction))
        return extraction

    def _call(self, block: dict):
        return self.client.beta.messages.parse(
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
                    "content": [block, {"type": "text", "text": "Extract this document."}],
                }
            ],
        )


def gemini_generate(
    client: genai.Client,
    models: tuple[str, ...],
    contents: list,
    config: genai_types.GenerateContentConfig,
    retry_waits: tuple[float, ...] = (5.0, 20.0, 40.0),
    sleep: Callable[[float], None] = time.sleep,
):
    """Call Gemini, trying each model in turn when it is overloaded (503) or rate-limited (429).

    The free tier limits requests per minute and its main models are often overloaded, so if every
    model is unavailable, wait and try them all again (`retry_waits` seconds between rounds).
    Returns (response, model that answered).
    """
    rate_limited = False
    for attempt in range(len(retry_waits) + 1):
        for model in models:
            try:
                return client.models.generate_content(model=model, contents=contents, config=config), model
            except genai_errors.ClientError as error:
                if error.code == 429:
                    rate_limited = True
                    continue
                if error.code in (401, 403):
                    raise ProviderError(503, "The Gemini API key is invalid or not allowed to use this model.") from error
                raise ProviderError(502, f"The AI service rejected the request: {error.message}") from error
            except genai_errors.ServerError as error:
                if error.code != 503:
                    raise ProviderError(502, "The AI service could not be reached. Try again.") from error
            except genai_errors.APIError as error:
                raise ProviderError(502, "The AI service could not be reached. Try again.") from error
        if attempt < len(retry_waits):
            sleep(retry_waits[attempt])
    if rate_limited:
        raise ProviderError(429, "The Gemini free-tier limit was reached. Try again later.")
    raise ProviderError(503, "All Gemini models are overloaded right now. Try again in a few minutes.")

class GeminiInvoiceExtractor:
    """Google Gemini. Its free tier may use prompts to improve Google's products: sample documents only.

    The free tier's main models are often overloaded (HTTP 503): see `gemini_generate`.
    `served_by` records the model that answered.
    """

    def __init__(
        self,
        client: genai.Client,
        model: str = GEMINI_MODEL,
        fallback_models: tuple[str, ...] = GEMINI_FALLBACK_MODELS,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.client = client
        self.model = model
        self.fallback_models = tuple(m for m in fallback_models if m != model)
        self.served_by = model
        self.sleep = sleep

    def extract(self, path: Path, content_type: str) -> InvoiceExtraction:
        if content_type != "application/pdf" and content_type not in SUPPORTED_IMAGE_TYPES:
            raise ExtractionError(f"Unsupported file type: {content_type}")
        document = genai_types.Part.from_bytes(data=path.read_bytes(), mime_type=content_type)
        config = genai_types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_json_schema=InvoiceExtraction.model_json_schema(),
        )

        response, self.served_by = gemini_generate(
            self.client,
            (self.model, *self.fallback_models),
            [document, "Extract this document."],
            config,
            sleep=self.sleep,
        )

        candidate = response.candidates[0] if response.candidates else None
        if candidate is not None and candidate.finish_reason == genai_types.FinishReason.MAX_TOKENS:
            raise ExtractionError("The document is too long to extract in one pass.")
        if not response.text:
            raise ExtractionError("The model declined to read this document or returned nothing.")
        try:
            extraction = InvoiceExtraction.model_validate_json(response.text)
        except ValidationError as error:
            raise ExtractionError("The model did not return valid structured data.") from error
        extraction.warnings.extend(check_totals(extraction))
        return extraction
