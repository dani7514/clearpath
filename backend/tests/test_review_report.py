import io

import pytest
from pypdf import PdfReader

from clearpath.report import amount, text


@pytest.fixture
def classified(client, knowledge_for_api):
    """A document with 2 extracted lines; line 1 classified as 85171390, line 2 failed."""
    from clearpath.main import get_classifier, get_extractor
    from tests.test_classification import StubClassifier
    from tests.test_extraction import StubExtractor, upload_invoice

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    client.app.dependency_overrides[get_classifier] = lambda: StubClassifier(knowledge_for_api, fail_on="Phone case")
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    client.post(f"{base}/extract")
    client.post(f"{base}/classify")
    return base


def pdf_text(content: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


# --- review ---------------------------------------------------------------------


def test_review_sets_code_used_by_estimate_and_checklist(client, classified):
    response = client.put(f"{classified}/lines/1/hs-code", json={"hs_code": "3304.10.00", "note": "checked"})
    assert response.status_code == 200
    assert response.json()["hs_code"] == "33041000"

    estimate = client.post(f"{classified}/estimate").json()
    assert [line["hs_code"] for line in estimate["lines"]] == ["85171390", "33041000"]
    checklist = client.post(f"{classified}/checklist").json()
    assert "efda-cosmetics" in {r["id"] for r in checklist["goods"]}

    lines = client.get(f"{classified}/classifications").json()
    assert [(l["item_index"], l["result"] is not None, l["review"] and l["review"]["hs_code"]) for l in lines] == [
        (0, True, None), (1, False, "33041000"),
    ]


def test_review_overrides_ai_suggestion_and_can_be_cleared(client, classified):
    client.put(f"{classified}/lines/0/hs-code", json={"hs_code": "85171310"})
    assert client.post(f"{classified}/checklist", json={"hs_codes": {"1": "33041000"}}).status_code == 200
    estimate = client.post(f"{classified}/estimate", json={"hs_codes": {"1": "33041000"}}).json()
    assert estimate["lines"][0]["hs_code"] == "85171310"

    assert client.delete(f"{classified}/lines/0/hs-code").status_code == 204
    estimate = client.post(f"{classified}/estimate", json={"hs_codes": {"1": "33041000"}}).json()
    assert estimate["lines"][0]["hs_code"] == "85171390"


def test_review_rejects_unknown_codes_and_lines(client, classified):
    assert client.put(f"{classified}/lines/0/hs-code", json={"hs_code": "12345678"}).status_code == 422
    assert client.put(f"{classified}/lines/9/hs-code", json={"hs_code": "85171390"}).status_code == 404


# --- report ---------------------------------------------------------------------


def test_report_with_full_estimate(client, classified):
    client.put(f"{classified}/lines/1/hs-code", json={"hs_code": "33041000"})
    client.put(f"{classified}/process/stages/deal", json={"done_on": "2026-12-01"})
    response = client.post(f"{classified}/report", json={"freight": "21", "incoterm": "CFR"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert 'filename="clearpath-invoice.pdf"' in response.headers["content-disposition"]

    content = pdf_text(response.content)
    assert "TOTAL TO PAY AT CUSTOMS" in content and "Total to pay" in content
    assert "8517.13.90" in content and "3304.10.00" in content
    assert "AI, high confidence" in content and "reviewed" in content
    assert "Telecom and radio equipment" in content and "Cosmetics" in content
    assert "Goods declaration" in content
    assert "Shipping process: Sea, through Djibouti" in content and "1 of 11 stages done" in content
    assert "Done 01 Dec 2026" in content and "Get the agency permits" in content
    assert "not an official customs assessment" in content


def test_report_without_estimate_explains_why(client, classified):
    response = client.post(f"{classified}/report")
    assert response.status_code == 200
    content = pdf_text(response.content)
    assert "No estimate" in content and "line 2 (HS code)" in content
    assert "Not checked, no HS code yet: line 2" in content


def test_report_requires_extraction(client):
    from tests.test_extraction import upload_invoice

    shipment_id, document_id = upload_invoice(client)
    assert client.post(f"/shipments/{shipment_id}/documents/{document_id}/report").status_code == 409


def test_text_and_amount_helpers():
    assert text("Lip balm – “matte” → ሀለ") == 'Lip balm - "matte" -> ??'
    assert amount(1500) == "1,500" and amount(1234.5) == "1,234.50" and amount(None) == "-"
