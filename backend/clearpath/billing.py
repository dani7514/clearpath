"""Paid plans through Chapa: birr (Telebirr, CBE Birr, M-Pesa, bank cards) or US dollars (international cards).

Chapa has no recurring billing, so a plan is a prepaid period: paying extends `paid_until` by a month or a year,
counted from the end of what the user already has (trial or plan), so no days are lost.

A payment is only ever applied after asking Chapa's verify endpoint, never on the word of a redirect or a webhook:
the callback, the webhook and the app's own status check all end in `settle`, which is idempotent.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from clearpath.accounts import SessionDep, UserDep, UserOut, _aware, _now, user_out
from clearpath.config import get_settings
from clearpath.credits import NAMES as PLAN_NAMES
from clearpath.credits import PACKS, PERIOD_DAYS, PRODUCTS, grant
from clearpath.models import Payment, User

PlanId = Literal["pack1", "pack5", "pack20", "monthly", "yearly"]
Currency = Literal["ETB", "USD"]


def prices() -> dict[str, dict[str, Decimal]]:
    s = get_settings()
    return {p: {"ETB": getattr(s, f"price_{p}_etb"), "USD": getattr(s, f"price_{p}_usd")} for p in PRODUCTS}


# --- Chapa ------------------------------------------------------------------------------------------------------


@dataclass
class ChapaStatus:
    status: str  # "success", "pending", "failed", ...
    amount: Decimal | None
    currency: str | None
    reference: str | None
    mode: str | None


class ChapaError(Exception):
    pass


class Chapa:
    def __init__(self, secret_key: str, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {secret_key}"}

    def initialize(self, body: dict) -> str:
        """Start a payment; returns the checkout page to send the user to."""
        try:
            response = httpx.post(f"{self.base_url}/transaction/initialize", json=body, headers=self.headers,
                                  timeout=20)
        except httpx.HTTPError as err:
            raise ChapaError("Chapa could not be reached") from err
        data = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        url = (data.get("data") or {}).get("checkout_url") if isinstance(data.get("data"), dict) else None
        if response.status_code >= 400 or not url:
            message = data.get("message")
            raise ChapaError(message if isinstance(message, str) else f"Chapa answered {response.status_code}")
        return url

    def verify(self, tx_ref: str) -> ChapaStatus | None:
        """What Chapa knows about the payment; None if it doesn't know it (yet)."""
        try:
            response = httpx.get(f"{self.base_url}/transaction/verify/{tx_ref}", headers=self.headers, timeout=20)
        except httpx.HTTPError as err:
            raise ChapaError("Chapa could not be reached") from err
        if response.status_code in (400, 404):
            return None
        if response.status_code >= 400:
            raise ChapaError(f"Chapa answered {response.status_code}")
        data = response.json().get("data") or {}
        if data.get("tx_ref") not in (None, tx_ref):
            return None
        try:
            amount = Decimal(str(data["amount"])) if data.get("amount") is not None else None
        except InvalidOperation:
            amount = None
        return ChapaStatus(status=str(data.get("status", "")).lower(), amount=amount,
                           currency=(data.get("currency") or None), reference=data.get("reference"),
                           mode=data.get("mode"))


def get_chapa() -> Chapa | None:
    settings = get_settings()
    if settings.chapa_secret_key is None:
        return None
    return Chapa(settings.chapa_secret_key.get_secret_value(), settings.chapa_base_url)


ChapaDep = Annotated[Chapa | None, Depends(get_chapa)]


def _need(chapa: Chapa | None) -> Chapa:
    if chapa is None:
        raise HTTPException(503, "Payments are not switched on yet")
    return chapa


# --- applying a payment -----------------------------------------------------------------------------------------


def settle(session: Session, payment: Payment, chapa: Chapa) -> Payment:
    """Ask Chapa about a pending payment and, if it was paid in full, extend the user's plan (once)."""
    if payment.status != "pending":
        return payment
    found = chapa.verify(payment.tx_ref)
    if found is None or found.status == "pending":
        return payment
    if found.status != "success":
        payment.status = "failed"
        session.commit()
        return payment
    if found.currency != payment.currency or found.amount is None or found.amount < payment.amount:
        payment.status = "mismatch"  # paid, but not what was asked: left for a person to look at
        payment.chapa_reference = found.reference
        session.commit()
        return payment

    # lock the user row so a webhook and the return page arriving together extend the plan only once
    user = session.scalar(select(User).where(User.id == payment.user_id).with_for_update())
    session.refresh(payment)
    if payment.status != "pending" or user is None:
        return payment
    now = _now()
    grant(session, user, payment.plan, f"pay:chapa:{payment.tx_ref}", now)
    payment.status = "paid"
    payment.paid_at = now
    payment.chapa_reference = found.reference
    session.commit()
    return payment


# --- schemas ----------------------------------------------------------------------------------------------------


class PlanOut(BaseModel):
    id: PlanId
    kind: Literal["credits", "plan"]
    name: str
    days: int | None  # plans
    credits: int | None  # packs
    prices: dict[str, Decimal]


class TelebirrInfo(BaseModel):
    number: str
    name: str | None


class PlansOut(BaseModel):
    enabled: bool  # Chapa (cards, birr and dollars)
    telebirr: TelebirrInfo | None  # transfer to the owner's Telebirr number
    plans: list[PlanOut]


class CheckoutIn(BaseModel):
    plan: PlanId
    currency: Currency


class CheckoutOut(BaseModel):
    tx_ref: str
    checkout_url: str


class PaymentOut(BaseModel):
    tx_ref: str
    plan: PlanId
    currency: Currency
    amount: Decimal
    status: Literal["pending", "paid", "failed", "mismatch"]
    created_at: datetime
    paid_at: datetime | None
    user: UserOut


def payment_out(payment: Payment, user: User) -> PaymentOut:
    return PaymentOut(tx_ref=payment.tx_ref, plan=payment.plan, currency=payment.currency, amount=payment.amount,
                      status=payment.status, created_at=_aware(payment.created_at),
                      paid_at=_aware(payment.paid_at) if payment.paid_at else None, user=user_out(user))


# --- routes -----------------------------------------------------------------------------------------------------

router = APIRouter(tags=["billing"])


@router.get("/billing/plans", response_model=PlansOut)
def plans(chapa: ChapaDep):
    s = get_settings()
    telebirr = TelebirrInfo(number=s.telebirr_number, name=s.telebirr_name) if s.telebirr_number else None
    return PlansOut(enabled=chapa is not None, telebirr=telebirr, plans=[
        PlanOut(id=plan, kind="credits" if plan in PACKS else "plan", name=PLAN_NAMES[plan],
                days=PERIOD_DAYS.get(plan), credits=PACKS.get(plan), prices=amounts)
        for plan, amounts in prices().items()
    ])


@router.post("/billing/checkout", response_model=CheckoutOut, status_code=201)
def checkout(body: CheckoutIn, user: UserDep, session: SessionDep, chapa: ChapaDep):
    chapa = _need(chapa)
    settings = get_settings()
    amount = prices()[body.plan][body.currency]
    tx_ref = "cp-" + secrets.token_hex(12)
    payment = Payment(tx_ref=tx_ref, user_id=user.id, plan=body.plan, currency=body.currency, amount=amount,
                      status="pending")
    session.add(payment)
    session.commit()

    first, _, last = (user.name or "").strip().partition(" ")
    request = {
        "amount": str(amount),
        "currency": body.currency,
        "email": user.email,
        "tx_ref": tx_ref,
        "callback_url": f"{settings.public_api_url.rstrip('/')}/billing/chapa/callback",
        "return_url": f"{settings.web_url.rstrip('/')}/account/?payment={tx_ref}",
        "customization": {"title": "ClearPath", "description": f"ClearPath {PLAN_NAMES[body.plan]}"},
        "meta": {"payment_reason": f"ClearPath {PLAN_NAMES[body.plan]}"},
    }
    if first:
        request["first_name"] = first[:50]
    if last:
        request["last_name"] = last.strip()[:50]
    try:
        url = chapa.initialize(request)
    except ChapaError as err:
        payment.status = "failed"
        session.commit()
        raise HTTPException(502, f"The payment could not be started: {err}") from err
    return CheckoutOut(tx_ref=tx_ref, checkout_url=url)


@router.get("/billing/payments/{tx_ref}", response_model=PaymentOut)
def payment_status(tx_ref: str, user: UserDep, session: SessionDep, chapa: ChapaDep):
    """The app asks this after Chapa sends the user back; a pending payment is checked with Chapa first."""
    payment = session.get(Payment, tx_ref)
    if payment is None or payment.user_id != user.id:
        raise HTTPException(404, "Payment not found")
    if chapa is not None:
        try:
            settle(session, payment, chapa)
        except ChapaError:
            pass  # still pending: the app asks again
    session.refresh(user)
    return payment_out(payment, user)


@router.get("/billing/payments", response_model=list[PaymentOut])
def my_payments(user: UserDep, session: SessionDep):
    rows = session.scalars(select(Payment).where(Payment.user_id == user.id, Payment.status != "failed")
                           .order_by(Payment.created_at.desc()).limit(50))
    return [payment_out(p, user) for p in rows]


def _settle_by_ref(tx_ref: str | None, session: Session, chapa: Chapa | None) -> None:
    if not tx_ref or chapa is None:
        return
    payment = session.get(Payment, tx_ref)
    if payment is not None:
        try:
            settle(session, payment, chapa)
        except ChapaError:
            pass


@router.get("/billing/chapa/callback", include_in_schema=False)
def chapa_callback(request: Request, session: SessionDep, chapa: ChapaDep):
    """Chapa calls this when a payment finishes. Its content is not trusted: the payment is verified with Chapa."""
    q = request.query_params
    _settle_by_ref(q.get("trx_ref") or q.get("tx_ref"), session, chapa)
    return Response(status_code=200)


@router.post("/billing/chapa/webhook", include_in_schema=False)
async def chapa_webhook(request: Request, session: SessionDep, chapa: ChapaDep):
    """Chapa's webhook, signed with the secret hash set in the Chapa dashboard."""
    secret = get_settings().chapa_webhook_secret
    if secret is None:
        raise HTTPException(404, "Not found")
    raw = await request.body()
    key = secret.get_secret_value().encode()
    expected = {hmac.new(key, raw, hashlib.sha256).hexdigest(), hmac.new(key, key, hashlib.sha256).hexdigest()}
    given = [request.headers.get("x-chapa-signature"), request.headers.get("chapa-signature")]
    if not any(g and any(hmac.compare_digest(g, e) for e in expected) for g in given):
        raise HTTPException(401, "Bad signature")
    try:
        event = await request.json()
    except ValueError:
        return Response(status_code=200)
    if isinstance(event, dict):
        _settle_by_ref(event.get("tx_ref"), session, chapa)
    return Response(status_code=200)

