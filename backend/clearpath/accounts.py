"""Accounts: sign-up and sign-in with email and password or with Google, signed-in devices, and the free trial.

The web app and the API are on different sites, so a session is a bearer token the app keeps and sends in the
Authorization header, not a cookie. Passwords are hashed with scrypt (standard library); tokens are random and
only their SHA-256 is stored.
"""

import hashlib
import hmac
import re
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from clearpath.config import get_settings
from clearpath.db import get_session
from clearpath.mailer import Mailer, get_mailer, mail_ready
from clearpath.models import AuthSession, PasswordReset, Shipment, ShipmentOwner, User

SessionDep = Annotated[Session, Depends(get_session)]

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1


# --- passwords and tokens ---------------------------------------------------------------------------------------


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, n, r, p, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                                dklen=len(digest) // 2)
    except ValueError:
        return False
    return hmac.compare_digest(actual.hex(), digest)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    """SQLite gives naive datetimes back; they are UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Enter a valid email address")
    return email


# --- schemas ----------------------------------------------------------------------------------------------------


class SignUpIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)
    name: str | None = Field(default=None, max_length=100)


class SignInIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class GoogleIn(BaseModel):
    credential: str = Field(min_length=20, max_length=4000, description="The ID token from Google Identity Services")


class UserOut(BaseModel):
    id: str
    email: str
    name: str | None
    created_at: datetime
    plan: Literal["trial", "paid", "expired"]
    trial_ends_at: datetime
    paid_until: datetime | None
    days_left: int  # in the trial or the paid period
    has_password: bool
    has_google: bool
    is_admin: bool = False
    credits: int = 0  # shipment credits left (pay per use)


class AuthOut(BaseModel):
    token: str
    user: UserOut


class MyShipment(BaseModel):
    id: str
    reference: str | None
    created_at: datetime
    destination: str
    document_id: str | None
    filename: str | None


class AuthConfig(BaseModel):
    google_client_id: str | None
    trial_days: int
    password_reset: bool = False  # email is set up, so "Forgot password?" works


class ForgotIn(BaseModel):
    email: str = Field(max_length=254)


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=200)


def user_out(user: User) -> UserOut:
    now = _now()
    trial_end = _aware(user.trial_ends_at)
    paid_until = _aware(user.paid_until) if user.paid_until else None
    if paid_until and paid_until > now:
        plan, end = "paid", paid_until
    elif trial_end > now:
        plan, end = "trial", trial_end
    else:
        plan, end = "expired", now
    return UserOut(
        id=user.id, email=user.email, name=user.name, created_at=_aware(user.created_at), plan=plan,
        trial_ends_at=trial_end, paid_until=paid_until, days_left=max(0, (end - now).days + (1 if end > now else 0)),
        has_password=user.password_hash is not None, has_google=user.google_sub is not None,
        is_admin=user.email.lower() in get_settings().admin_email_set(),
        credits=_credits(user),
    )


def _credits(user: User) -> int:
    from clearpath.credits import balance

    session = object_session(user)
    return balance(session, user.id) if session is not None and user.id else 0


# --- dependencies -----------------------------------------------------------------------------------------------


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization[:7].lower() == "bearer ":
        return authorization[7:].strip() or None
    return None


def optional_user(session: SessionDep, authorization: Annotated[str | None, Header()] = None) -> User | None:
    """The signed-in user, or None. A missing, unknown or expired token is treated as signed out."""
    token = _bearer(authorization)
    if token is None:
        return None
    row = session.get(AuthSession, _token_hash(token))
    if row is None or _aware(row.expires_at) <= _now():
        return None
    return session.get(User, row.user_id)


def required_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    return user


OptionalUserDep = Annotated[User | None, Depends(optional_user)]
UserDep = Annotated[User, Depends(required_user)]

GoogleVerifier = Callable[[str], dict]


def verify_google_credential(credential: str) -> dict:
    """Google's own check of the ID token: signature, expiry and issuer. Returns its claims."""
    response = httpx.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": credential}, timeout=10)
    if response.status_code != 200:
        raise HTTPException(401, "Google sign-in failed: the sign-in was not accepted")
    return response.json()


def get_google_verifier() -> GoogleVerifier:
    return verify_google_credential


GoogleVerifierDep = Annotated[GoogleVerifier, Depends(get_google_verifier)]


# --- routes -----------------------------------------------------------------------------------------------------


def _start_session(session: Session, user: User) -> AuthOut:
    token = secrets.token_urlsafe(32)
    session.add(AuthSession(token_hash=_token_hash(token), user_id=user.id,
                            expires_at=_now() + timedelta(days=get_settings().session_days)))
    session.commit()
    session.refresh(user)
    return AuthOut(token=token, user=user_out(user))


def _new_user(email: str, name: str | None) -> User:
    return User(email=email, name=(name or "").strip() or None,
                trial_ends_at=_now() + timedelta(days=get_settings().trial_days))


router = APIRouter(tags=["accounts"])


@router.get("/auth/config", response_model=AuthConfig)
def auth_config():
    """What the sign-in page offers: Google only when it is set up."""
    settings = get_settings()
    return AuthConfig(google_client_id=settings.google_client_id, trial_days=settings.trial_days,
                      password_reset=mail_ready())


@router.post("/auth/signup", response_model=AuthOut, status_code=201)
def sign_up(body: SignUpIn, session: SessionDep):
    email = normalize_email(body.email)
    if session.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(409, "An account with this email already exists: sign in instead")
    user = _new_user(email, body.name)
    user.password_hash = hash_password(body.password)
    session.add(user)
    session.flush()
    return _start_session(session, user)


@router.post("/auth/login", response_model=AuthOut)
def sign_in(body: SignInIn, session: SessionDep):
    user = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None or not check_password(body.password, user.password_hash):
        if user is not None and user.password_hash is None:
            raise HTTPException(401, "This account signs in with Google: use the Google button")
        raise HTTPException(401, "Wrong email or password")
    return _start_session(session, user)


@router.post("/auth/google", response_model=AuthOut)
def sign_in_with_google(body: GoogleIn, session: SessionDep, verify: GoogleVerifierDep):
    client_id = get_settings().google_client_id
    if not client_id:
        raise HTTPException(404, "Google sign-in is not set up")
    claims = verify(body.credential)
    if claims.get("aud") != client_id or claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(401, "Google sign-in failed: the sign-in was not for ClearPath")
    if str(claims.get("email_verified")).lower() != "true" or not claims.get("email") or not claims.get("sub"):
        raise HTTPException(401, "Google sign-in failed: the Google account has no verified email")
    user = session.scalar(select(User).where(User.google_sub == claims["sub"]))
    if user is None:  # first Google sign-in: join the account with the same (Google-verified) email, or make one
        email = normalize_email(claims["email"])
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            user = _new_user(email, claims.get("name"))
            session.add(user)
        user.google_sub = claims["sub"]
        session.flush()
    return _start_session(session, user)


@router.post("/auth/logout", status_code=204)
def sign_out(session: SessionDep, authorization: Annotated[str | None, Header()] = None):
    token = _bearer(authorization)
    if token:
        row = session.get(AuthSession, _token_hash(token))
        if row is not None:
            session.delete(row)
            session.commit()
    return Response(status_code=204)


MailerDep = Annotated[Mailer | None, Depends(get_mailer)]
RESETS_PER_HOUR = 3


def _reset_email(link: str, minutes: int) -> tuple[str, str, str]:
    subject = "Reset your ClearPath password"
    text = (f"Someone asked to reset the password of your ClearPath account.\n\n"
            f"Choose a new password here (the link works once, for {minutes} minutes):\n{link}\n\n"
            f"If it wasn't you, ignore this email: your password stays the same.\n\nClearPath")
    html = f"""<div style="font-family:Arial,sans-serif;max-width:480px;margin:auto;color:#0f172a">
<p style="font-size:20px;font-weight:bold;color:#047857">ClearPath</p>
<p>Someone asked to reset the password of your ClearPath account.</p>
<p><a href="{link}" style="display:inline-block;background:#047857;color:#fff;padding:12px 20px;border-radius:10px;
text-decoration:none;font-weight:bold">Choose a new password</a></p>
<p style="color:#475569;font-size:13px">The link works once, for {minutes} minutes. If it wasn't you, ignore this
email: your password stays the same.</p></div>"""
    return subject, text, html


@router.post("/auth/forgot", status_code=202)
def forgot_password(body: ForgotIn, session: SessionDep, mailer: MailerDep, background: BackgroundTasks):
    """Email a one-time link to choose a new password. The answer is the same whether or not the account exists."""
    if mailer is None:
        raise HTTPException(503, "Password reset by email is not set up yet")
    answer = {"detail": "If an account exists for this email, we've sent a link to reset the password."}
    user = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None:
        return answer
    now = _now()
    recent = session.scalars(select(PasswordReset).where(
        PasswordReset.user_id == user.id, PasswordReset.created_at > now - timedelta(hours=1))).all()
    if len(recent) >= RESETS_PER_HOUR:
        return answer  # quietly: no flood of emails
    token = secrets.token_urlsafe(32)
    minutes = get_settings().reset_link_minutes
    session.add(PasswordReset(token_hash=_token_hash(token), user_id=user.id, expires_at=now + timedelta(minutes=minutes)))
    session.commit()
    link = f"{get_settings().web_url.rstrip('/')}/reset-password/?token={token}"
    background.add_task(_send_quietly, mailer, user.email, *_reset_email(link, minutes))
    return answer


def _send_quietly(mailer: Mailer, to: str, subject: str, text: str, html: str) -> None:
    import logging

    try:
        mailer(to, subject, text, html)
    except Exception:  # noqa: BLE001 - a mail failure must not show who has an account
        logging.getLogger(__name__).exception("Could not send the password reset email")


@router.post("/auth/reset", response_model=AuthOut)
def reset_password(body: ResetIn, session: SessionDep):
    """Set a new password with the emailed link; every other device is signed out."""
    row = session.get(PasswordReset, _token_hash(body.token))
    if row is None or row.used_at is not None or _aware(row.expires_at) <= _now():
        raise HTTPException(400, "This link has expired or was already used. Ask for a new one.")
    user = session.get(User, row.user_id)
    if user is None:
        raise HTTPException(400, "This link has expired or was already used. Ask for a new one.")
    user.password_hash = hash_password(body.password)
    row.used_at = _now()
    for other in session.scalars(select(PasswordReset).where(PasswordReset.user_id == user.id,
                                                             PasswordReset.used_at.is_(None))):
        other.used_at = row.used_at  # older links stop working too
    for device in session.scalars(select(AuthSession).where(AuthSession.user_id == user.id)):
        session.delete(device)
    session.flush()
    return _start_session(session, user)


@router.get("/auth/me", response_model=UserOut)
def me(user: UserDep):
    return user_out(user)


@router.get("/me/shipments", response_model=list[MyShipment])
def my_shipments(user: UserDep, session: SessionDep):
    """The user's shipments with an invoice, newest first (tracking-only lists are left out)."""
    shipments = session.scalars(
        select(Shipment).join(ShipmentOwner, ShipmentOwner.shipment_id == Shipment.id)
        .where(ShipmentOwner.user_id == user.id).order_by(Shipment.created_at.desc()).limit(200)
    ).unique()
    out = []
    for shipment in shipments:
        invoice = next((d for d in shipment.documents if d.kind == "invoice"), None) or (
            shipment.documents[0] if shipment.documents else None)
        if invoice is None:
            continue
        out.append(MyShipment(id=shipment.id, reference=shipment.reference, created_at=_aware(shipment.created_at),
                              destination=shipment.destination, document_id=invoice.id, filename=invoice.filename))
    return out


def require_active(user: User | None) -> None:
    """New shipments need an account whose trial or plan is running (unless ACCOUNTS_REQUIRED is off)."""
    if not get_settings().accounts_required:
        return
    if user is None:
        raise HTTPException(401, "Sign in or create a free account to start a shipment")
    status = user_out(user)
    if status.plan == "expired" and status.credits <= 0:
        raise HTTPException(402, "Your free trial or plan has ended. Buy shipment credits or choose a plan on your "
                                 "Account page to keep creating shipments.")


def own_shipment(session: Session, shipment: Shipment, user: User | None) -> None:
    """Record who made the shipment, when they are signed in."""
    if user is not None:
        session.add(ShipmentOwner(shipment_id=shipment.id, user_id=user.id))

