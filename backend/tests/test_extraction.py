from types import SimpleNamespace

import pytest

import anthropic
import httpx
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from clearpath.extraction import (
    ClaudeInvoiceExtractor,
    ExtractionError,
    GeminiInvoiceExtractor,
    InvoiceExtraction,
    LineItem,
    ProviderError,
    check_totals,
)
from clearpath.main import get_extractor


def sample_extraction(**overrides) -> InvoiceExtraction:
    values = dict(
        document_type="commercial_invoice",
        invoice_number="INV-001",
        currency="USD",
        incoterm="FOB",
        invoice_total=2100.0,
        line_items=[
            LineItem(description="Smartphone, 6.5in, 128GB", quantity=10, unit="pcs", unit_price=150, total_price=1500),
            LineItem(description="Phone case, silicone", quantity=200, unit="pcs", unit_price=3, total_price=600),
        ],
    )
    values.update(overrides)
    return InvoiceExtraction(**values)


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.calls: list[dict] = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def fake_client(stop_reason="end_turn", parsed=None):
    messages = FakeMessages(SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed))
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


# --- check_totals -------------------------------------------------------


def test_check_totals_passes_consistent_invoice():
    assert check_totals(sample_extraction()) == []


def test_check_totals_flags_line_arithmetic():
    extraction = sample_extraction()
    extraction.line_items[0].total_price = 1400
    extraction.invoice_total = 2000
    warnings = check_totals(extraction)
    assert len(warnings) == 1 and warnings[0].startswith("Line 1:")


def test_check_totals_flags_invoice_total():
    warnings = check_totals(sample_extraction(invoice_total=2500))
    assert warnings == ["Line totals add up to 2,100.00, but the invoice total is 2,500.00."]


def test_check_totals_accepts_total_including_freight():
    assert check_totals(sample_extraction(invoice_total=2350, freight_cost=200, insurance_cost=50)) == []


# --- ClaudeInvoiceExtractor ---------------------------------------------------


def test_extractor_sends_pdf_and_returns_checked_result(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    client, messages = fake_client(parsed=sample_extraction(invoice_total=9999))

    result = ClaudeInvoiceExtractor(client).extract(pdf, "application/pdf")

    call = messages.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
    assert call["output_format"] is InvoiceExtraction
    assert call["messages"][0]["content"][0]["type"] == "document"
    assert any("invoice total" in w for w in result.warnings)


def test_extractor_sends_images_as_image_blocks(tmp_path):
    photo = tmp_path / "invoice.jpg"
    photo.write_bytes(b"\xff\xd8\xff")
    client, messages = fake_client(parsed=sample_extraction())
    ClaudeInvoiceExtractor(client).extract(photo, "image/jpeg")
    block = messages.calls[0]["messages"][0]["content"][0]
    assert block["type"] == "image" and block["source"]["media_type"] == "image/jpeg"


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_extractor_raises_on_incomplete_response(tmp_path, stop_reason):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    client, _ = fake_client(stop_reason=stop_reason, parsed=None)
    with pytest.raises(ExtractionError):
        ClaudeInvoiceExtractor(client).extract(pdf, "application/pdf")


class RaisingMessages:
    def __init__(self, error):
        self.error = error

    def parse(self, **kwargs):
        raise self.error


def test_claude_extractor_reports_api_rejection_reason(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    message = "Your credit balance is too low to access the Anthropic API."
    error = anthropic.BadRequestError(
        message,
        response=httpx.Response(400, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")),
        body={"type": "error", "error": {"type": "invalid_request_error", "message": message}},
    )
    client = SimpleNamespace(beta=SimpleNamespace(messages=RaisingMessages(error)))
    with pytest.raises(ProviderError) as raised:
        ClaudeInvoiceExtractor(client).extract(pdf, "application/pdf")
    assert raised.value.status_code == 502
    assert "credit balance is too low" in raised.value.message


# --- GeminiInvoiceExtractor ---------------------------------------------


class FakeGeminiModels:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def gemini_client(text=None, finish=genai_types.FinishReason.STOP, error=None):
    response = SimpleNamespace(candidates=[SimpleNamespace(finish_reason=finish)], text=text)
    models = FakeGeminiModels(response, error)
    return SimpleNamespace(models=models), models


def test_gemini_extractor_parses_json_and_checks_totals(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    client, models = gemini_client(text=sample_extraction(invoice_total=9999).model_dump_json())

    result = GeminiInvoiceExtractor(client, model="gemini-test").extract(pdf, "application/pdf")

    call = models.calls[0]
    assert call["model"] == "gemini-test"
    assert call["config"].response_mime_type == "application/json"
    assert call["contents"][0].inline_data.mime_type == "application/pdf"
    assert len(result.line_items) == 2
    assert any("invoice total" in w for w in result.warnings)


def test_gemini_extractor_rejects_invalid_json(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    client, _ = gemini_client(text='{"not": "an invoice"}')
    with pytest.raises(ExtractionError):
        GeminiInvoiceExtractor(client).extract(pdf, "application/pdf")


def test_gemini_extractor_reports_empty_and_truncated_answers(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    for client, _ in (gemini_client(text=None), gemini_client(text="{", finish=genai_types.FinishReason.MAX_TOKENS)):
        with pytest.raises(ExtractionError):
            GeminiInvoiceExtractor(client).extract(pdf, "application/pdf")


@pytest.mark.parametrize("code, expected_status", [(429, 429), (403, 503), (400, 502)])
def test_gemini_extractor_maps_client_errors(tmp_path, code, expected_status):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    error = genai_errors.ClientError(code, {"error": {"code": code, "message": "boom", "status": "X"}})
    client, _ = gemini_client(error=error)
    with pytest.raises(ProviderError) as raised:
        GeminiInvoiceExtractor(client, sleep=lambda _: None).extract(pdf, "application/pdf")
    assert raised.value.status_code == expected_status


def test_gemini_extractor_moves_on_when_a_model_is_rate_limited(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    limited = genai_errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    models = PerModelGemini({"main": limited}, sample_extraction().model_dump_json())
    extractor = GeminiInvoiceExtractor(SimpleNamespace(models=models), model="main", fallback_models=("lite",))
    extractor.extract(pdf, "application/pdf")
    assert extractor.served_by == "lite"


# --- API ------------------------------------------------------------------


class StubExtractor:
    model = "stub-model"

    def __init__(self, result=None, error=None):
        self.result = result or sample_extraction()
        self.error = error

    def extract(self, path, content_type):
        if self.error:
            raise self.error
        return self.result


def upload_invoice(client) -> tuple[str, str]:
    shipment = client.post("/shipments", json={}).json()
    document = client.post(
        f"/shipments/{shipment['id']}/documents",
        files={"file": ("invoice.pdf", b"%PDF-1.4 test", "application/pdf")},
    ).json()
    return shipment["id"], document["id"]


def test_extract_endpoint_stores_result(client):
    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    shipment_id, document_id = upload_invoice(client)

    response = client.post(f"/shipments/{shipment_id}/documents/{document_id}/extract")
    assert response.status_code == 200
    assert len(response.json()["data"]["line_items"]) == 2

    stored = client.get(f"/shipments/{shipment_id}/documents/{document_id}/extraction").json()
    assert stored["model"] == "stub-model"
    assert stored["data"]["line_items"][0]["description"] == "Smartphone, 6.5in, 128GB"


def test_extract_endpoint_reports_extraction_errors(client):
    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor(error=ExtractionError("Unreadable"))
    shipment_id, document_id = upload_invoice(client)
    response = client.post(f"/shipments/{shipment_id}/documents/{document_id}/extract")
    assert response.status_code == 422
    assert response.json()["detail"] == "Unreadable"


def test_extract_endpoint_returns_provider_errors(client):
    message = "The AI service rejected the request: Your credit balance is too low."
    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor(error=ProviderError(502, message))
    shipment_id, document_id = upload_invoice(client)
    response = client.post(f"/shipments/{shipment_id}/documents/{document_id}/extract")
    assert response.status_code == 502
    assert response.json()["detail"] == message


def test_extract_endpoint_without_api_key(client, monkeypatch):
    from clearpath.config import Settings, get_settings

    shipment_id, document_id = upload_invoice(client)
    no_key = get_settings().model_copy(update={"anthropic_api_key": None})
    assert isinstance(no_key, Settings)
    monkeypatch.setattr("clearpath.main.get_settings", lambda: no_key)
    response = client.post(f"/shipments/{shipment_id}/documents/{document_id}/extract")
    assert response.status_code == 503


def test_extraction_not_found_before_extract(client):
    shipment_id, document_id = upload_invoice(client)
    response = client.get(f"/shipments/{shipment_id}/documents/{document_id}/extraction")
    assert response.status_code == 404


def test_get_extractor_selects_gemini(monkeypatch):
    from pydantic import SecretStr

    from clearpath.config import get_settings

    settings = get_settings().model_copy(
        update={"extraction_provider": "gemini", "gemini_api_key": SecretStr("test"), "gemini_model": "gemini-x"}
    )
    monkeypatch.setattr("clearpath.main.get_settings", lambda: settings)
    extractor = get_extractor()
    assert isinstance(extractor, GeminiInvoiceExtractor)
    assert extractor.model == "gemini-x"


def test_get_extractor_gemini_without_key(monkeypatch):
    from fastapi import HTTPException

    from clearpath.config import get_settings

    settings = get_settings().model_copy(update={"extraction_provider": "gemini", "gemini_api_key": None})
    monkeypatch.setattr("clearpath.main.get_settings", lambda: settings)
    with pytest.raises(HTTPException) as raised:
        get_extractor()
    assert raised.value.status_code == 503 and "GEMINI_API_KEY" in raised.value.detail


def overloaded() -> genai_errors.ServerError:
    return genai_errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})


class PerModelGemini:
    """Fails with the given error for listed models, answers for the rest."""

    def __init__(self, failing: dict, text: str):
        self.failing = failing
        self.text = text
        self.tried: list[str] = []

    def generate_content(self, *, model, **kwargs):
        self.tried.append(model)
        if model in self.failing:
            raise self.failing[model]
        return SimpleNamespace(candidates=[SimpleNamespace(finish_reason=genai_types.FinishReason.STOP)], text=self.text)


def test_gemini_extractor_falls_back_when_model_is_overloaded(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    models = PerModelGemini({"main": overloaded()}, sample_extraction().model_dump_json())
    extractor = GeminiInvoiceExtractor(SimpleNamespace(models=models), model="main", fallback_models=("lite",))

    result = extractor.extract(pdf, "application/pdf")

    assert models.tried == ["main", "lite"]
    assert extractor.served_by == "lite"
    assert len(result.line_items) == 2


def test_gemini_extractor_reports_when_all_models_are_overloaded(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    models = PerModelGemini({"main": overloaded(), "lite": overloaded()}, "{}")
    waits: list[float] = []
    extractor = GeminiInvoiceExtractor(
        SimpleNamespace(models=models), model="main", fallback_models=("lite",), sleep=waits.append
    )
    with pytest.raises(ProviderError) as raised:
        extractor.extract(pdf, "application/pdf")
    assert raised.value.status_code == 503
    assert "overloaded" in raised.value.message
    assert waits == [5.0, 20.0, 40.0]  # waited between rounds
    assert models.tried == ["main", "lite"] * 4


def test_gemini_extractor_retries_after_waiting(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")

    class RecoversLater(PerModelGemini):
        def generate_content(self, *, model, **kwargs):
            if len(self.tried) >= 2:  # both models overloaded in the first round only
                self.failing = {}
            return super().generate_content(model=model, **kwargs)

    models = RecoversLater({"main": overloaded(), "lite": overloaded()}, sample_extraction().model_dump_json())
    extractor = GeminiInvoiceExtractor(
        SimpleNamespace(models=models), model="main", fallback_models=("lite",), sleep=lambda _: None
    )
    assert len(extractor.extract(pdf, "application/pdf").line_items) == 2
    assert extractor.served_by == "main"


def test_gemini_extractor_does_not_fall_back_on_client_errors(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    bad_request = genai_errors.ClientError(400, {"error": {"code": 400, "message": "bad", "status": "INVALID"}})
    models = PerModelGemini({"main": bad_request}, "{}")
    extractor = GeminiInvoiceExtractor(SimpleNamespace(models=models), model="main", fallback_models=("lite",))
    with pytest.raises(ProviderError):
        extractor.extract(pdf, "application/pdf")
    assert models.tried == ["main"]
