"""Sending email through any SMTP server (Gmail with an app password, Brevo, Zoho, ...). Off until SMTP_HOST is set."""

import smtplib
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


def get_mailer() -> Mailer | None:
    return send_smtp if get_settings().smtp_host else None
