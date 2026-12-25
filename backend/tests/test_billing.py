"""Paid plans through Chapa, with a fake Chapa: checkout, verification, extending the plan once, the webhook."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from clearpath.billing import ChapaError, ChapaStatus, get_chapa
from clearpath.config import get_settings


class FakeChapa:
    def __init__(self):
        self.started: list[dict] = []
        self.answers: dict[str, ChapaStatus | None] = {}
        self.verified = 0
        self.fail_start = False

    def initialize(self, body: dict) -> str:
        if self.fail_start:
            raise ChapaError("currency not allowed")
        self.started.append(body)
        return f"https://checkout.chapa.test/{body['tx_ref']}"

    def verify(self, tx_ref: str) -> ChapaStatus | None:
        self.verified += 1
        return self.answers.get(tx_ref)


def paid(amount: str, currency: str = "ETB") -> ChapaStatus:
    return ChapaStatus(status="success", amount=Decimal(amount), currency=currency, reference="APabc", mode="test")


@pytest.fixture
def chapa(client):
    fake = FakeChapa()
    client.app.dependency_overrides[get_chapa] = lambda: fake
    yield fake
    client.app.dependency_overrides.pop(get_chapa, None)


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def sign_up(client, email="amina@example.com"):
    return client.post("/auth/signup", json={"email": email, "password": "correct horse 1", "name": "Amina Bekele"}).json()


def test_plans_are_off_without_a_key(client):
    body = client.get("/billing/plans").json()
    assert body["enabled"] is False
    assert [p["id"] for p in body["plans"]] == ["pack1", "pack5", "pack20", "monthly", "yearly"]
    monthly = body["plans"][3]
    assert monthly["prices"] == {"ETB": "1000", "USD": "10"} and monthly["kind"] == "plan" and monthly["days"] == 30
    assert body["plans"][1]["kind"] == "credits" and body["plans"][1]["credits"] == 5
    token = sign_up(client)["token"]
    assert client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"},
                       headers=auth(token)).status_code == 503


def test_checkout_needs_an_account(client, chapa):
    assert client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}).status_code == 401


def test_paying_extends_the_plan_once_from_the_end_of_the_trial(client, chapa):
    account = sign_up(client)
    token, trial_end = account["token"], datetime.fromisoformat(account["user"]["trial_ends_at"])
    started = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token))
    assert started.status_code == 201
    tx_ref = started.json()["tx_ref"]
    assert started.json()["checkout_url"].endswith(tx_ref)
    sent = chapa.started[0]
    assert sent["amount"] == "1000" and sent["currency"] == "ETB" and sent["email"] == "amina@example.com"
    assert sent["first_name"] == "Amina" and sent["last_name"] == "Bekele"
    assert sent["return_url"].endswith(f"/account/?payment={tx_ref}")
    assert sent["callback_url"].endswith("/billing/chapa/callback")
    assert len(sent["customization"]["title"]) <= 16

    # not paid yet
    status = client.get(f"/billing/payments/{tx_ref}", headers=auth(token)).json()
    assert status["status"] == "pending" and status["user"]["plan"] == "trial"

    chapa.answers[tx_ref] = paid("1000.00")
    status = client.get(f"/billing/payments/{tx_ref}", headers=auth(token)).json()
    assert status["status"] == "paid"
    assert status["user"]["plan"] == "paid"
    paid_until = datetime.fromisoformat(status["user"]["paid_until"])
    assert abs(paid_until - (trial_end + timedelta(days=30))) < timedelta(seconds=5)  # trial days kept

    # the callback and a second look change nothing
    verified = chapa.verified
    assert client.get(f"/billing/chapa/callback?trx_ref={tx_ref}&status=success").status_code == 200
    again = client.get(f"/billing/payments/{tx_ref}", headers=auth(token)).json()
    assert again["user"]["paid_until"] == status["user"]["paid_until"]
    assert chapa.verified == verified  # a settled payment is not asked about again

    history = client.get("/billing/payments", headers=auth(token)).json()
    assert [p["tx_ref"] for p in history] == [tx_ref]


def test_a_second_payment_adds_to_the_paid_period(client, chapa):
    token = sign_up(client)["token"]
    refs = []
    for plan in ("monthly", "yearly"):
        ref = client.post("/billing/checkout", json={"plan": plan, "currency": "USD"}, headers=auth(token)).json()["tx_ref"]
        chapa.answers[ref] = paid("10" if plan == "monthly" else "100", "USD")
        refs.append(client.get(f"/billing/payments/{ref}", headers=auth(token)).json())
    first = datetime.fromisoformat(refs[0]["user"]["paid_until"])
    second = datetime.fromisoformat(refs[1]["user"]["paid_until"])
    assert abs(second - first - timedelta(days=365)) < timedelta(seconds=5)


def test_wrong_amount_or_currency_is_not_applied(client, chapa):
    token = sign_up(client)["token"]
    ref = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token)).json()["tx_ref"]
    chapa.answers[ref] = paid("10", "ETB")
    body = client.get(f"/billing/payments/{ref}", headers=auth(token)).json()
    assert body["status"] == "mismatch" and body["user"]["plan"] == "trial"

    ref = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token)).json()["tx_ref"]
    chapa.answers[ref] = paid("1000", "USD")
    assert client.get(f"/billing/payments/{ref}", headers=auth(token)).json()["status"] == "mismatch"


def test_failed_payment(client, chapa):
    token = sign_up(client)["token"]
    ref = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token)).json()["tx_ref"]
    chapa.answers[ref] = ChapaStatus(status="failed", amount=None, currency=None, reference=None, mode="test")
    body = client.get(f"/billing/payments/{ref}", headers=auth(token)).json()
    assert body["status"] == "failed" and body["user"]["plan"] == "trial"


def test_chapa_refusing_to_start(client, chapa):
    token = sign_up(client)["token"]
    chapa.fail_start = True
    response = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token))
    assert response.status_code == 502 and "currency not allowed" in response.json()["detail"]


def test_someone_elses_payment_is_hidden(client, chapa):
    token = sign_up(client)["token"]
    ref = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token)).json()["tx_ref"]
    other = sign_up(client, email="other@example.com")["token"]
    assert client.get(f"/billing/payments/{ref}", headers=auth(other)).status_code == 404


def test_an_expired_user_can_pay_and_start_shipments_again(client, chapa, session_factory, monkeypatch):
    from clearpath.models import User

    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    get_settings.cache_clear()
    token = sign_up(client)["token"]
    with session_factory() as session:
        user = session.query(User).one()
        user.trial_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
        session.commit()
    assert client.post("/shipments", json={}, headers=auth(token)).status_code == 402
    ref = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token)).json()["tx_ref"]
    chapa.answers[ref] = paid("1000")
    body = client.get(f"/billing/payments/{ref}", headers=auth(token)).json()
    assert body["user"]["plan"] == "paid" and body["user"]["days_left"] == 30
    assert client.post("/shipments", json={}, headers=auth(token)).status_code == 201


def test_webhook_checks_the_signature_then_verifies(client, chapa, monkeypatch):
    token = sign_up(client)["token"]
    ref = client.post("/billing/checkout", json={"plan": "monthly", "currency": "ETB"}, headers=auth(token)).json()["tx_ref"]
    body = json.dumps({"event": "charge.success", "tx_ref": ref, "status": "success"}).encode()

    assert client.post("/billing/chapa/webhook", content=body).status_code == 404  # no secret set: off

    monkeypatch.setenv("CHAPA_WEBHOOK_SECRET", "hook-secret")
    get_settings.cache_clear()
    good = hmac.new(b"hook-secret", body, hashlib.sha256).hexdigest()
    assert client.post("/billing/chapa/webhook", content=body,
                       headers={"x-chapa-signature": "0" * 64}).status_code == 401
    assert client.get(f"/billing/payments/{ref}", headers=auth(token)).json()["status"] == "pending"

    # a correctly signed event is still only applied once Chapa's verify confirms it
    assert client.post("/billing/chapa/webhook", content=body, headers={"x-chapa-signature": good}).status_code == 200
    assert client.get(f"/billing/payments/{ref}", headers=auth(token)).json()["status"] == "pending"
    chapa.answers[ref] = paid("1000")
    assert client.post("/billing/chapa/webhook", content=body, headers={"x-chapa-signature": good}).status_code == 200
    assert client.get(f"/billing/payments/{ref}", headers=auth(token)).json()["user"]["plan"] == "paid"


@pytest.mark.parametrize("value", ["1,000 ETB", "ETB 1000", "1000", " 1 000 birr ", "1000.00"])
def test_prices_written_like_people_write_them(monkeypatch, value):
    monkeypatch.setenv("PRICE_MONTHLY_ETB", value)
    get_settings.cache_clear()
    assert get_settings().price_monthly_etb == Decimal("1000")


def test_a_price_that_is_not_a_number_is_refused(monkeypatch):
    monkeypatch.setenv("PRICE_MONTHLY_ETB", "free")
    get_settings.cache_clear()
    with pytest.raises(Exception, match="write the price as a number"):
        get_settings()
