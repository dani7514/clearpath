"""Forgot password: a one-time emailed link (with a fake mailer), no hint whether an account exists."""

import re
from datetime import datetime, timedelta, timezone

import pytest

from clearpath.mailer import get_mailer


class FakeMailer:
    def __init__(self):
        self.sent: list[tuple[str, str, str, str]] = []

    def __call__(self, to, subject, text, html):
        self.sent.append((to, subject, text, html))

    def token(self, i=-1):
        return re.search(r"token=([\w-]+)", self.sent[i][2]).group(1)


@pytest.fixture
def mail(client, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    from clearpath.config import get_settings
    get_settings.cache_clear()
    fake = FakeMailer()
    client.app.dependency_overrides[get_mailer] = lambda: fake
    yield fake
    client.app.dependency_overrides.pop(get_mailer, None)


def sign_up(client, email="amina@example.com", password="old password 1"):
    return client.post("/auth/signup", json={"email": email, "password": password}).json()


def test_off_without_email(client):
    assert client.get("/auth/config").json()["password_reset"] is False
    assert client.post("/auth/forgot", json={"email": "a@example.com"}).status_code == 503


def test_reset_with_the_emailed_link(client, mail):
    assert client.get("/auth/config").json()["password_reset"] is True
    first = sign_up(client)
    answer = client.post("/auth/forgot", json={"email": " Amina@Example.com "})
    assert answer.status_code == 202
    assert len(mail.sent) == 1 and mail.sent[0][0] == "amina@example.com"
    assert "/reset-password/?token=" in mail.sent[0][2] and "Choose a new password" in mail.sent[0][3]

    done = client.post("/auth/reset", json={"token": mail.token(), "password": "new password 2"})
    assert done.status_code == 200 and done.json()["user"]["email"] == "amina@example.com"
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {first['token']}"}).status_code == 401
    assert client.post("/auth/login", json={"email": "amina@example.com", "password": "old password 1"}).status_code == 401
    assert client.post("/auth/login", json={"email": "amina@example.com", "password": "new password 2"}).status_code == 200

    again = client.post("/auth/reset", json={"token": mail.token(), "password": "third password 3"})
    assert again.status_code == 400 and "expired or was already used" in again.json()["detail"]


def test_unknown_email_gets_the_same_answer_and_no_mail(client, mail):
    sign_up(client)
    known = client.post("/auth/forgot", json={"email": "amina@example.com"})
    unknown = client.post("/auth/forgot", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    assert [m[0] for m in mail.sent] == ["amina@example.com"]


def test_only_the_newest_link_is_needed_and_old_ones_stop_working(client, mail):
    sign_up(client)
    client.post("/auth/forgot", json={"email": "amina@example.com"})
    client.post("/auth/forgot", json={"email": "amina@example.com"})
    old, new = mail.token(0), mail.token(1)
    assert client.post("/auth/reset", json={"token": new, "password": "new password 2"}).status_code == 200
    assert client.post("/auth/reset", json={"token": old, "password": "other password"}).status_code == 400


def test_expired_link(client, mail, session_factory):
    from clearpath.models import PasswordReset

    sign_up(client)
    client.post("/auth/forgot", json={"email": "amina@example.com"})
    with session_factory() as session:
        session.query(PasswordReset).one().expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        session.commit()
    assert client.post("/auth/reset", json={"token": mail.token(), "password": "new password 2"}).status_code == 400


def test_at_most_three_emails_an_hour(client, mail):
    sign_up(client)
    for _ in range(5):
        assert client.post("/auth/forgot", json={"email": "amina@example.com"}).status_code == 202
    assert len(mail.sent) == 3


def test_google_only_account_can_add_a_password(client, mail, session_factory):
    from clearpath.models import User

    sign_up(client)
    with session_factory() as session:
        user = session.query(User).one()
        user.password_hash, user.google_sub = None, "google-123"
        session.commit()
    client.post("/auth/forgot", json={"email": "amina@example.com"})
    done = client.post("/auth/reset", json={"token": mail.token(), "password": "new password 2"}).json()
    assert done["user"]["has_password"] and done["user"]["has_google"]


def test_short_password_and_made_up_token(client, mail):
    sign_up(client)
    client.post("/auth/forgot", json={"email": "amina@example.com"})
    assert client.post("/auth/reset", json={"token": mail.token(), "password": "short"}).status_code == 422
    assert client.post("/auth/reset", json={"token": "x" * 40, "password": "new password 2"}).status_code == 400


def test_brevo_is_used_when_its_key_is_set(client, monkeypatch):
    import httpx

    from clearpath import mailer
    from clearpath.config import get_settings

    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test")
    monkeypatch.setenv("MAIL_FROM", "ClearPath <owner@example.com>")
    get_settings.cache_clear()
    assert client.get("/auth/config").json()["password_reset"] is True
    assert mailer.get_mailer() is mailer.send_brevo

    calls = []

    def fake_post(url, headers, json, timeout):
        calls.append((url, headers, json))
        return httpx.Response(201, json={"messageId": "<1@brevo>"})

    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    mailer.send_brevo("amina@example.com", "Hi", "text", "<p>html</p>")
    url, headers, body = calls[0]
    assert url == "https://api.brevo.com/v3/smtp/email" and headers["api-key"] == "xkeysib-test"
    assert body["sender"] == {"name": "ClearPath", "email": "owner@example.com"}
    assert body["to"] == [{"email": "amina@example.com"}] and body["htmlContent"] == "<p>html</p>"

    monkeypatch.setattr(mailer.httpx, "post", lambda *a, **k: httpx.Response(401, text='{"message":"Key not found"}'))
    with pytest.raises(RuntimeError, match="401"):
        mailer.send_brevo("amina@example.com", "Hi", "text", "<p>html</p>")


def test_brevo_falls_back_to_the_smtp_username_as_sender(monkeypatch):
    from clearpath import mailer
    from clearpath.config import get_settings

    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test")
    monkeypatch.setenv("SMTP_USERNAME", "owner@gmail.com")
    get_settings.cache_clear()
    assert mailer._sender() == ("ClearPath", "owner@gmail.com")


def test_the_gmail_relay_comes_first(client, monkeypatch):
    import httpx

    from clearpath import mailer
    from clearpath.config import get_settings

    monkeypatch.setenv("MAIL_RELAY_URL", "https://script.google.com/macros/s/abc/exec")
    monkeypatch.setenv("MAIL_RELAY_SECRET", "s3cret")
    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test")
    get_settings.cache_clear()
    assert client.get("/auth/config").json()["password_reset"] is True
    assert mailer.get_mailer() is mailer.send_relay

    calls = []

    def fake_post(url, json, timeout, follow_redirects):
        calls.append((url, json, follow_redirects))
        return httpx.Response(200, json={"ok": True, "left_today": 99})

    monkeypatch.setattr(mailer.httpx, "post", fake_post)
    mailer.send_relay("amina@example.com", "Hi", "text", "<p>html</p>")
    url, body, follows = calls[0]
    assert url.endswith("/exec") and follows
    assert body["secret"] == "s3cret" and body["to"] == "amina@example.com" and body["html"] == "<p>html</p>"

    monkeypatch.setattr(mailer.httpx, "post", lambda *a, **k: httpx.Response(200, json={"ok": False, "error": "wrong secret"}))
    with pytest.raises(RuntimeError, match="wrong secret"):
        mailer.send_relay("amina@example.com", "Hi", "text", "<p>html</p>")
    monkeypatch.setattr(mailer.httpx, "post", lambda *a, **k: httpx.Response(200, text="<html>Sign in</html>"))
    with pytest.raises(RuntimeError, match="did not send"):
        mailer.send_relay("amina@example.com", "Hi", "text", "<p>html</p>")
