"""Accounts: email and password, Google (with a fake Google), sessions, the trial and saved shipments."""

from datetime import datetime, timedelta, timezone

import pytest

from clearpath.accounts import check_password, get_google_verifier, hash_password
from clearpath.config import get_settings


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def sign_up(client, email="Amina@Example.com", password="correct horse 1", name="Amina"):
    return client.post("/auth/signup", json={"email": email, "password": password, "name": name})


def test_password_hash_round_trip():
    stored = hash_password("s3cret-pass")
    assert stored.startswith("scrypt$") and "s3cret" not in stored
    assert check_password("s3cret-pass", stored)
    assert not check_password("s3cret-pasS", stored)
    assert not check_password("anything", None) and not check_password("anything", "garbage")
    assert hash_password("same") != hash_password("same")  # salted


def test_sign_up_sign_in_me_and_sign_out(client):
    created = sign_up(client)
    assert created.status_code == 201
    body = created.json()
    user = body["user"]
    assert user["email"] == "amina@example.com" and user["name"] == "Amina"
    assert user["plan"] == "trial" and user["days_left"] == 14
    assert user["has_password"] and not user["has_google"]

    assert sign_up(client, email="amina@example.com").status_code == 409
    assert sign_up(client, email="not-an-email").status_code == 422
    assert sign_up(client, email="b@example.com", password="short").status_code == 422

    assert client.post("/auth/login", json={"email": "amina@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code == 401
    login = client.post("/auth/login", json={"email": " AMINA@example.com ", "password": "correct horse 1"})
    token = login.json()["token"]
    assert token != body["token"]  # one session per device

    assert client.get("/auth/me", headers=auth(token)).json()["email"] == "amina@example.com"
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=auth("made-up")).status_code == 401

    assert client.post("/auth/logout", headers=auth(token)).status_code == 204
    assert client.get("/auth/me", headers=auth(token)).status_code == 401
    assert client.get("/auth/me", headers=auth(body["token"])).status_code == 200  # the other device stays in


def test_trial_ends(client, session_factory):
    from clearpath.models import User

    token = sign_up(client).json()["token"]
    with session_factory() as session:
        user = session.query(User).one()
        user.trial_ends_at = datetime.now(timezone.utc) - timedelta(hours=1)
        session.commit()
    me = client.get("/auth/me", headers=auth(token)).json()
    assert (me["plan"], me["days_left"]) == ("expired", 0)

    with session_factory() as session:
        user = session.query(User).one()
        user.paid_until = datetime.now(timezone.utc) + timedelta(days=30)
        session.commit()
    assert client.get("/auth/me", headers=auth(token)).json()["plan"] == "paid"


def test_shipments_are_kept_for_the_signed_in_user(client):
    from tests.test_extraction import upload_invoice

    token = sign_up(client).json()["token"]
    assert client.get("/me/shipments", headers=auth(token)).json() == []

    mine = client.post("/shipments", json={"reference": "PO-7"}, headers=auth(token)).json()["id"]
    client.post(f"/shipments/{mine}/documents", files={"file": ("invoice.pdf", b"%PDF-1.4 test", "application/pdf")},
                data={"kind": "invoice"})
    client.post("/shipments", json={"reference": "Tracking"}, headers=auth(token))  # no invoice: not listed
    upload_invoice(client)  # someone signed out: not theirs

    listed = client.get("/me/shipments", headers=auth(token)).json()
    assert [(s["id"], s["reference"], s["filename"]) for s in listed] == [(mine, "PO-7", "invoice.pdf")]

    other = sign_up(client, email="other@example.com").json()["token"]
    assert client.get("/me/shipments", headers=auth(other)).json() == []


@pytest.fixture
def google_on(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "clearpath-test.apps.googleusercontent.com")
    get_settings.cache_clear()
    claims = {"aud": "clearpath-test.apps.googleusercontent.com", "iss": "https://accounts.google.com",
              "sub": "g-123", "email": "amina@example.com", "email_verified": "true", "name": "Amina G"}
    client.app.dependency_overrides[get_google_verifier] = lambda: (lambda credential: dict(claims))
    return claims


def test_google_sign_in_is_off_without_a_client_id(client):
    assert client.get("/auth/config").json()["google_client_id"] is None
    assert client.post("/auth/google", json={"credential": "x" * 40}).status_code == 404


def test_google_makes_or_joins_the_account(client, google_on):
    assert client.get("/auth/config").json()["google_client_id"] == google_on["aud"]
    sign_up(client)  # the same email, with a password

    joined = client.post("/auth/google", json={"credential": "x" * 40}).json()["user"]
    assert joined["email"] == "amina@example.com" and joined["has_google"] and joined["has_password"]
    again = client.post("/auth/google", json={"credential": "x" * 40}).json()["user"]
    assert again["id"] == joined["id"]


def test_google_only_account_and_rejected_tokens(client, google_on):
    google_on.update(email="new@example.com", sub="g-456")
    user = client.post("/auth/google", json={"credential": "x" * 40}).json()["user"]
    assert user["plan"] == "trial" and not user["has_password"]
    refused = client.post("/auth/login", json={"email": "new@example.com", "password": "anything"})
    assert refused.status_code == 401 and "Google" in refused.json()["detail"]

    google_on["aud"] = "someone-else.apps.googleusercontent.com"
    assert client.post("/auth/google", json={"credential": "x" * 40}).status_code == 401
    google_on.update(aud="clearpath-test.apps.googleusercontent.com", email_verified="false")
    assert client.post("/auth/google", json={"credential": "x" * 40}).status_code == 401


def test_a_shipment_needs_an_active_account(client, monkeypatch, session_factory):
    from clearpath.models import User

    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    get_settings.cache_clear()
    refused = client.post("/shipments", json={})
    assert refused.status_code == 401 and "free account" in refused.json()["detail"]

    token = sign_up(client).json()["token"]
    assert client.post("/shipments", json={}, headers=auth(token)).status_code == 201

    with session_factory() as session:
        session.query(User).one().trial_ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        session.commit()
    ended = client.post("/shipments", json={}, headers=auth(token))
    assert ended.status_code == 402 and "trial has ended" in ended.json()["detail"]

    with session_factory() as session:
        session.query(User).one().paid_until = datetime.now(timezone.utc) + timedelta(days=30)
        session.commit()
    assert client.post("/shipments", json={}, headers=auth(token)).status_code == 201
