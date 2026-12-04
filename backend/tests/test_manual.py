"""Typed-in goods: no file, no AI, the user's own HS codes."""

import pytest

from clearpath.config import get_settings


GOODS = {
    "currency": "usd",
    "incoterm": "fob",
    "country_of_origin": "China",
    "freight_cost": 100,
    "line_items": [
        {"description": "Smartphones", "quantity": 10, "unit": "pcs", "total_price": 1000, "hs_code": "8517.13.90"},
        {"description": "Lipstick", "total_price": 200, "hs_code": "33041000"},
        {"description": "Something without a code yet", "quantity": 2, "total_price": 50},
    ],
}


def typed_in(client, goods=GOODS):
    shipment = client.post("/shipments", json={"reference": "PO-1"}).json()
    return shipment["id"], client.post(f"/shipments/{shipment['id']}/manual-invoice", json=goods)


def test_typed_in_goods_work_like_a_read_invoice(client):
    shipment_id, response = typed_in(client)
    assert response.status_code == 201
    body = response.json()
    assert body["document"]["kind"] == "manual" and body["extraction"]["model"] == "manual"
    data = body["extraction"]["data"]
    assert (data["currency"], data["incoterm"], data["invoice_total"]) == ("USD", "FOB", 1250)
    assert data["line_items"][0]["unit_price"] == 100

    base = f"/shipments/{shipment_id}/documents/{body['document']['id']}"
    lines = client.get(f"{base}/classifications").json()
    assert [(l["item_index"], l["review"]["hs_code"]) for l in lines] == [(0, "85171390"), (1, "33041000")]

    # the estimate waits for the third code, like any invoice
    assert client.post(f"{base}/estimate").status_code == 422
    client.put(f"{base}/lines/2/hs-code", json={"hs_code": "33041000"})
    estimate = client.post(f"{base}/estimate").json()
    assert [l["hs_code"] for l in estimate["lines"]] == ["85171390", "33041000", "33041000"]
    assert float(estimate["freight"]) == 100

    checklist = client.post(f"{base}/checklist").json()
    assert {"eca-telecom", "efda-cosmetics"} <= {r["id"] for r in checklist["goods"]}
    assert client.get(f"{base}/process").json()["total"] > 0
    report = client.post(f"{base}/report")
    assert report.status_code == 200 and report.headers["content-type"] == "application/pdf"
    from clearpath.main import get_extractor
    from tests.test_extraction import StubExtractor

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    assert client.post(f"{base}/extract").status_code == 409  # nothing to read


@pytest.mark.parametrize("change, message", [
    ({"currency": "XYZ"}, "No customs exchange rate for XYZ"),
    ({"line_items": [{"description": "Phone", "total_price": 5, "hs_code": "12345678"}]}, "Line 1: 12345678"),
])
def test_typed_in_goods_are_checked(client, change, message):
    _, response = typed_in(client, {**GOODS, **change})
    assert response.status_code == 422 and message in response.json()["detail"]


def test_typed_in_goods_need_lines_and_values(client):
    assert typed_in(client, {**GOODS, "line_items": []})[1].status_code == 422
    bad = {**GOODS, "line_items": [{"description": "Phone", "total_price": 0}]}
    assert typed_in(client, bad)[1].status_code == 422


def test_demo_never_sends_visitor_goods_to_the_ai(client, monkeypatch, knowledge_for_api):
    from clearpath.main import get_classifier

    class NoAI:
        model = "none"

        def classify(self, *args):
            raise AssertionError("the AI was called")

    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()
    client.app.dependency_overrides[get_classifier] = lambda: NoAI()

    shipment_id, response = typed_in(client)
    assert response.status_code == 201  # typing goods in works in the demo
    base = f"/shipments/{shipment_id}/documents/{response.json()['document']['id']}"
    refused = client.post(f"{base}/classify")
    assert refused.status_code == 403 and "only handles the sample invoices" in refused.json()["detail"]
    assert client.post("/classify", json={"description": "anything"}).status_code == 403
