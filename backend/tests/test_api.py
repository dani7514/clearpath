def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "demo_mode": False}


def test_get_tariff_line(client):
    response = client.get("/tariff/3304.1000")
    assert response.status_code == 200
    body = response.json()
    assert body["hs_code"] == "33041000"
    assert body["excise_rate"] == 100.0


def test_get_unknown_tariff_line(client):
    assert client.get("/tariff/99999999").status_code == 404


def test_search_tariff_by_code_prefix(client):
    codes = [line["hs_code"] for line in client.get("/tariff/search", params={"q": "8517"}).json()]
    assert codes == ["85171310", "85171390"]


def test_search_tariff_by_a_longer_foreign_code_falls_back_to_8_then_6_digits(client):
    def search(q):
        return [line["hs_code"] for line in client.get("/tariff/search", params={"q": q}).json()]

    assert search("8517131000") == ["85171310"]
    assert search("8517.13.99.00") == ["85171310", "85171390"]
    assert search("85179") == []


def test_search_tariff_by_words(client):
    codes = [line["hs_code"] for line in client.get("/tariff/search", params={"q": "lip make-up"}).json()]
    assert "33041000" in codes


def test_hs_tree(client):
    chapters = client.get("/hs/root/children").json()
    assert [c["code"] for c in chapters] == ["33", "85"]
    headings = client.get("/hs/85/children").json()
    assert headings == [{"code": "8517", "title": "Telephone sets, including smartphones", "level": 4}]


def test_latest_exchange_rates(client):
    rates = {r["currency"]: r["rate_etb"] for r in client.get("/exchange-rates/latest").json()}
    assert rates == {"USD": 163.07}


def test_upload_invoice(client, tmp_path):
    shipment = client.post("/shipments", json={"reference": "PO-1"}).json()
    response = client.post(
        f"/shipments/{shipment['id']}/documents",
        files={"file": ("invoice.pdf", b"%PDF-1.4 test", "application/pdf")},
        data={"kind": "invoice"},
    )
    assert response.status_code == 201
    assert response.json()["size_bytes"] == len(b"%PDF-1.4 test")

    stored = list((tmp_path / "uploads" / shipment["id"]).iterdir())
    assert len(stored) == 1 and stored[0].suffix == ".pdf"

    documents = client.get(f"/shipments/{shipment['id']}").json()["documents"]
    assert [d["filename"] for d in documents] == ["invoice.pdf"]


def test_upload_rejects_unsupported_type(client):
    shipment = client.post("/shipments", json={}).json()
    response = client.post(
        f"/shipments/{shipment['id']}/documents",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_upload_to_unknown_shipment(client):
    response = client.post(
        "/shipments/missing/documents",
        files={"file": ("invoice.pdf", b"%PDF", "application/pdf")},
    )
    assert response.status_code == 404


def test_cors_allows_any_local_dev_port(client):
    for origin in ("http://localhost:3001", "http://127.0.0.1:3000"):
        response = client.options(
            "/tariff/search", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
        )
        assert response.headers.get("access-control-allow-origin") == origin


def test_cors_rejects_other_sites(client):
    response = client.options(
        "/tariff/search", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" not in response.headers
