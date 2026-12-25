"""Pay per use: credit packs bought by Telebirr, one credit spent per shipment once its invoice is read."""

from datetime import datetime, timedelta, timezone

import pytest

from clearpath.config import get_settings
from clearpath.telebirr import get_receipt_fetcher, parse_receipt
from tests.test_telebirr import receipt_page


@pytest.fixture
def setup(client, monkeypatch, session_factory):
    monkeypatch.setenv("TELEBIRR_NUMBER", "0912345678")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    get_settings.cache_clear()
    pages = {}
    client.app.dependency_overrides[get_receipt_fetcher] = lambda: (lambda no: parse_receipt(pages[no]))
    yield pages
    client.app.dependency_overrides.pop(get_receipt_fetcher, None)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


GOODS = {"currency": "USD", "incoterm": "FOB", "country_of_origin": "China",
         "line_items": [{"description": "Laptop computers", "quantity": 10, "unit": "pcs", "total_price": 5000}]}


def expired_user(client, session_factory):
    from clearpath.models import User

    token = client.post("/auth/signup", json={"email": "amina@example.com", "password": "correct horse 1"}).json()["token"]
    with session_factory() as session:
        session.query(User).one().trial_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
        session.commit()
    return token


def me(client, token):
    return client.get("/auth/me", headers=auth(token)).json()


def test_a_pack_gives_credits_and_each_shipment_uses_one(client, setup, session_factory):
    token = expired_user(client, session_factory)
    assert me(client, token)["credits"] == 0
    assert client.post("/shipments", json={}, headers=auth(token)).status_code == 402

    setup["CHQ0FJ4050"] = receipt_page(receipt_no="CHQ0FJ4050", amount="600.00")
    bought = client.post("/billing/telebirr", json={"plan": "pack5", "receipt_no": "CHQ0FJ4050"}, headers=auth(token))
    assert bought.status_code == 201 and bought.json()["status"] == "paid"
    assert me(client, token)["credits"] == 5 and me(client, token)["plan"] == "expired"

    # opening a shipment is free until goods are read or typed in; then one credit, once
    shipment = client.post("/shipments", json={}, headers=auth(token)).json()["id"]
    assert me(client, token)["credits"] == 5
    made = client.post(f"/shipments/{shipment}/manual-invoice", json=GOODS, headers=auth(token))
    assert made.status_code == 201, made.text
    assert me(client, token)["credits"] == 4
    assert client.post(f"/shipments/{shipment}/manual-invoice", json=GOODS, headers=auth(token)).status_code == 201
    assert me(client, token)["credits"] == 4  # the same shipment again: free

    for _ in range(4):
        s = client.post("/shipments", json={}, headers=auth(token)).json()["id"]
        assert client.post(f"/shipments/{s}/manual-invoice", json=GOODS, headers=auth(token)).status_code == 201
    assert me(client, token)["credits"] == 0
    assert client.post("/shipments", json={}, headers=auth(token)).status_code == 402


def test_a_running_trial_uses_no_credits(client, setup):
    token = client.post("/auth/signup", json={"email": "b@example.com", "password": "correct horse 1"}).json()["token"]
    setup["CHQ0FJ4051"] = receipt_page(receipt_no="CHQ0FJ4051", amount="150.00")
    assert client.post("/billing/telebirr", json={"plan": "pack1", "receipt_no": "CHQ0FJ4051"},
                       headers=auth(token)).json()["status"] == "paid"
    s = client.post("/shipments", json={}, headers=auth(token)).json()["id"]
    client.post(f"/shipments/{s}/manual-invoice", json=GOODS, headers=auth(token))
    assert me(client, token)["credits"] == 1 and me(client, token)["plan"] == "trial"


def test_too_little_for_the_pack_is_refused(client, setup, session_factory):
    token = expired_user(client, session_factory)
    setup["CHQ0FJ4052"] = receipt_page(receipt_no="CHQ0FJ4052", amount="150.00")
    refused = client.post("/billing/telebirr", json={"plan": "pack20", "receipt_no": "CHQ0FJ4052"}, headers=auth(token))
    assert refused.status_code == 422 and "2000 Birr" in refused.json()["detail"]
    assert me(client, token)["credits"] == 0
