"""Sending email. Render's free plan blocks mail ports, so the first two go over HTTPS:

1. MAIL_RELAY_URL: a Google Apps Script in the owner's Gmail (docs/gmail-relay.gs) sends it from that Gmail.
2. BREVO_API_KEY: Brevo's web API.
3. SMTP_HOST: any SMTP server (works on hosts that allow mail ports).

The first one that is set is used; with none, email is off."""

import smtplib

import httpx
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from clearpath.config import get_settings

Mailer = Callable[[str, str, str, str], None]  # to, subject, text, html


def send_smtp(to: str, subject: str, text: str, html: str) -> None:
    s = get_settings()
    message = EmailMessage()
    sender = s.mail_from or s.smtp_username or ""
    message["From"] = sender if "<" in sender else formataddr(("ClearPath", sender))
    message["To"] = to
    message["Subject"] = subject
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1].strip("> ") or None)
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    password = s.smtp_password.get_secret_value() if s.smtp_password else None
    context = ssl.create_default_context()
    if s.smtp_port == 465:
        with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=context, timeout=20) as server:
            if s.smtp_username:
                server.login(s.smtp_username, password or "")
            server.send_message(message)
    else:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as server:
            server.ehlo()
            if server.has_extn("starttls"):
                server.starttls(context=context)
                server.ehlo()
            elif s.smtp_username:
                raise RuntimeError("The mail server offers no encryption: the password is not sent")
            if s.smtp_username:
                server.login(s.smtp_username, password or "")
            server.send_message(message)


def _sender() -> tuple[str, str]:
    s = get_settings()
    raw = (s.mail_from or s.smtp_username or "").strip()
    if "<" in raw:
        name, _, email = raw.partition("<")
        return name.strip().strip('"') or "ClearPath", email.strip("> ")
    return "ClearPath", raw


def send_brevo(to: str, subject: str, text: str, html: str) -> None:
    s = get_settings()
    name, email = _sender()
    response = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={"api-key": s.brevo_api_key.get_secret_value(), "accept": "application/json"},
        json={"sender": {"name": name, "email": email}, "to": [{"email": to}], "subject": subject,
              "textContent": text, "htmlContent": html},
        timeout=20,
    )
    if response.status_code >= 300:
        raise RuntimeError(f"Brevo refused the email ({response.status_code}): {response.text[:300]}")


def send_relay(to: str, subject: str, text: str, html: str) -> None:
    s = get_settings()
    # Apps Script answers a POST with a redirect to the result, so redirects are followed
    response = httpx.post(s.mail_relay_url, json={
        "secret": s.mail_relay_secret.get_secret_value() if s.mail_relay_secret else "",
        "to": to, "subject": subject, "text": text, "html": html, "name": _sender()[0],
    }, timeout=30, follow_redirects=True)
    try:
        answer = response.json()
    except ValueError:
        answer = {}
    if response.status_code >= 300 or not answer.get("ok"):
        reason = answer.get("error") or response.text[:200]
        raise RuntimeError(f"The Gmail relay did not send the email ({response.status_code}): {reason}")


def mail_ready() -> bool:
    s = get_settings()
    return bool(s.mail_relay_url or (s.brevo_api_key and _sender()[1]) or s.smtp_host)


def get_mailer() -> Mailer | None:
    s = get_settings()
    if s.mail_relay_url:
        return send_relay
    if s.brevo_api_key and _sender()[1]:
        return send_brevo
    return send_smtp if s.smtp_host else None
