from types import SimpleNamespace

import pytest

from clearpath.extraction import (
    ExtractionError,
    InvoiceExtraction,
    InvoiceExtractor,
    LineItem,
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


# --- InvoiceExtractor ---------------------------------------------------


def test_extractor_sends_pdf_and_returns_checked_result(tmp_path):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    client, messages = fake_client(parsed=sample_extraction(invoice_total=9999))

    result = InvoiceExtractor(client).extract(pdf, "application/pdf")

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
    InvoiceExtractor(client).extract(photo, "image/jpeg")
    block = messages.calls[0]["messages"][0]["content"][0]
    assert block["type"] == "image" and block["source"]["media_type"] == "image/jpeg"


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_extractor_raises_on_incomplete_response(tmp_path, stop_reason):
    pdf = tmp_path / "invoice.pdf"
    pdf.write_bytes(b"%PDF")
    client, _ = fake_client(stop_reason=stop_reason, parsed=None)
    with pytest.raises(ExtractionError):
        InvoiceExtractor(client).extract(pdf, "application/pdf")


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


def test_extract_endpoint_shows_api_rejection_reason(client):
    import anthropic
    import httpx

    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    message = "Your credit balance is too low to access the Anthropic API."
    error = anthropic.BadRequestError(
        message,
        response=httpx.Response(400, request=request),
        body={"type": "error", "error": {"type": "invalid_request_error", "message": message}},
    )
    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor(error=error)
    shipment_id, document_id = upload_invoice(client)
    response = client.post(f"/shipments/{shipment_id}/documents/{document_id}/extract")
    assert response.status_code == 502
    assert "credit balance is too low" in response.json()["detail"]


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
