"""Paying for a plan by Telebirr transfer to the owner's own Telebirr number (no merchant account needed).

The user sends the plan price, then enters the transaction number from the Telebirr SMS. ClearPath opens Ethio
Telecom's public receipt for that number and checks it: completed, paid to the configured number, at least the
price, recent, and never used before. A receipt that clearly fails is refused; one that can't be read or checked
(the receipt site may block servers outside Ethiopia) waits for an admin to approve it by hand.
"""

import html
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from clearpath.accounts import SessionDep, UserDep, UserOut, _aware, _now, user_out
from clearpath.config import get_settings
from clearpath.credits import grant
from clearpath.models import TelebirrPayment, User

EAT = timezone(timedelta(hours=3))
RECEIPT_NO = re.compile(r"^[A-Z0-9]{8,14}$")
MAX_AGE = timedelta(days=3)


# --- reading a receipt ------------------------------------------------------------------------------------------


@dataclass
class Receipt:
    receipt_no: str | None
    payer_name: str | None
    credited_name: str | None
    credited_number: str | None
    status: str | None
    paid_at: datetime | None
    settled: Decimal | None
    total: Decimal | None


class ReceiptUnavailable(Exception):
    """The receipt site could not be reached or answered with something unexpected."""


class ReceiptNotFound(Exception):
    """The receipt site says there is no such receipt."""


def _cells(page: str) -> list[str]:
    cells = re.findall(r"<td[^>]*>(.*?)</td>", page, flags=re.S | re.I)
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in cells]


def _after(cells: list[str], label: str) -> str | None:
    """The value for a label (labels are "Amharic/English"): the rest of the label's own cell when the receipt puts
    both in one cell (as it does for the transaction status), else the first non-empty cell after it."""
    needle = label.lower()
    for i, cell in enumerate(cells):
        at = cell.lower().find(needle)
        if at >= 0:
            rest = cell[at + len(needle):].strip(" :.-")
            return rest or next((c for c in cells[i + 1:i + 4] if c), None)
    return None


def _amount(text: str | None) -> Decimal | None:
    if not text:
        return None
    match = re.search(r"\d[\d,]*(?:\.\d+)?", text)
    try:
        return Decimal(match.group(0).replace(",", "")) if match else None
    except InvalidOperation:
        return None


def parse_receipt(page: str) -> Receipt:
    if "request is not correct" in page.lower():
        raise ReceiptNotFound()
    cells = _cells(page)
    date = re.search(r"(\d{2})-(\d{2})-(\d{4})\s+(\d{2}):(\d{2}):(\d{2})", page)
    paid_at = None
    if date:
        d, m, y, hh, mm, ss = (int(x) for x in date.groups())
        try:
            paid_at = datetime(y, m, d, hh, mm, ss, tzinfo=EAT)
        except ValueError:
            paid_at = None
    settled = re.search(r"Settled\s+Amount.*?<td[^>]*>\s*([\d,]+(?:\.\d+)?)\s*Birr", page, flags=re.S | re.I)
    receipt_no = re.search(r'class="[^"]*receipttableTd2[^"]*"[^>]*>\s*([A-Z0-9]{8,14})\s*<', page)
    return Receipt(
        receipt_no=receipt_no.group(1) if receipt_no else None,
        payer_name=_after(cells, "Payer Name"),
        credited_name=_after(cells, "Credited Party name"),
        credited_number=_after(cells, "Credited party account no"),
        status=_after(cells, "transaction status"),
        paid_at=paid_at,
        settled=_amount(settled.group(1)) if settled else None,
        total=_amount(_after(cells, "Total Paid Amount")),
    )


def fetch_receipt(receipt_no: str) -> Receipt:
    url = get_settings().telebirr_receipt_url.rstrip("/") + "/" + receipt_no
    error: Exception | None = None
    for _ in range(3):  # the receipt site often doesn't answer the first time
        try:
            response = httpx.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}, timeout=12)
            break
        except httpx.HTTPError as err:
            error = err
    else:
        raise ReceiptUnavailable(f"the receipt site could not be reached ({type(error).__name__})") from error
    if response.status_code != 200:
        raise ReceiptUnavailable(f"the receipt site answered {response.status_code}")
    return parse_receipt(response.text)


def get_receipt_fetcher():
    return fetch_receipt


FetcherDep = Annotated[object, Depends(get_receipt_fetcher)]


# --- checking it ------------------------------------------------------------------------------------------------


def _digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def _same_number(shown: str | None, mine: str) -> bool:
    """The receipt may show 2519..., 09... or a masked number: compare the visible digits at the end."""
    shown_digits, my_digits = _digits(shown), _digits(mine)
    if len(shown_digits) < 4:
        return False
    return my_digits.endswith(shown_digits[-4:]) and (
        "*" in (shown or "") or my_digits[-9:] == shown_digits[-9:])


def judge(receipt: Receipt, receipt_no: str, price: Decimal, now: datetime) -> tuple[Literal["paid", "review", "rejected"], str]:
    settings = get_settings()
    if receipt.receipt_no and receipt.receipt_no != receipt_no:
        return "review", "the receipt shows a different number"
    if receipt.status is None and receipt.credited_number is None:
        return "review", "the receipt could not be read"
    if receipt.status and receipt.status.lower() not in ("completed", "success", "successful"):
        return "rejected", f"the transfer is not completed (status: {receipt.status})"
    if receipt.credited_number and not _same_number(receipt.credited_number, settings.telebirr_number or ""):
        return "rejected", "the money was sent to a different Telebirr number"
    amount = receipt.settled or receipt.total
    if amount is None:
        return "review", "the amount could not be read"
    if amount < price:
        return "rejected", f"{amount} Birr was paid; the plan costs {price} Birr"
    if receipt.paid_at is None:
        return "review", "the payment date could not be read"
    if receipt.paid_at < now - MAX_AGE:
        return "review", "the transfer is older than 3 days"
    if receipt.credited_number is None:
        return "review", "the receiving number could not be read"
    wanted = (settings.telebirr_name or "").strip().lower()
    if wanted and receipt.credited_name and wanted.split()[0] not in receipt.credited_name.lower():
        return "review", f"the receiver's name on the receipt is {receipt.credited_name}"
    return "paid", "checked against the Telebirr receipt"




# --- schemas and routes -----------------------------------------------------------------------------------------


class TelebirrIn(BaseModel):
    plan: Literal["pack1", "pack5", "pack20", "monthly", "yearly"]
    receipt_no: str = Field(min_length=6, max_length=40)


class TelebirrOut(BaseModel):
    id: int
    receipt_no: str
    plan: str
    amount: Decimal
    status: Literal["paid", "review", "rejected"]
    note: str | None
    payer_name: str | None
    paid_amount: Decimal | None
    created_at: datetime
    user: UserOut | None = None
    email: str | None = None


def telebirr_out(p: TelebirrPayment, user: User | None = None, email: str | None = None) -> TelebirrOut:
    return TelebirrOut(id=p.id, receipt_no=p.receipt_no, plan=p.plan, amount=p.amount, status=p.status, note=p.note,
                       payer_name=p.payer_name, paid_amount=p.paid_amount, created_at=_aware(p.created_at),
                       user=user_out(user) if user else None, email=email)


router = APIRouter(tags=["billing"])


def telebirr_enabled() -> bool:
    return bool(get_settings().telebirr_number)


@router.post("/billing/telebirr", response_model=TelebirrOut, status_code=201)
def pay_by_telebirr(body: TelebirrIn, user: UserDep, session: SessionDep, fetch: FetcherDep):
    if not telebirr_enabled():
        raise HTTPException(503, "Telebirr payments are not switched on yet")
    from clearpath.billing import prices

    receipt_no = re.sub(r"\s+", "", body.receipt_no).upper()
    if not RECEIPT_NO.match(receipt_no):
        raise HTTPException(422, "That doesn't look like a Telebirr transaction number: copy it from the SMS, "
                                 "e.g. CHQ0FJ403O")
    existing = session.scalar(select(TelebirrPayment).where(TelebirrPayment.receipt_no == receipt_no))
    if existing is not None:
        if existing.user_id == user.id and existing.status == "review":
            return _check_again(session, existing, user, fetch)
        if existing.user_id == user.id and existing.status == "paid":
            raise HTTPException(409, "This payment is already confirmed on your account")
        raise HTTPException(409, "This transaction number has already been used")
    price = prices()[body.plan]["ETB"]
    now = _now()

    receipt: Receipt | None = None
    try:
        receipt = fetch(receipt_no)
        status, note = judge(receipt, receipt_no, price, now)
    except ReceiptNotFound:
        raise HTTPException(422, "Telebirr has no receipt with this transaction number. Check it against the SMS.")
    except ReceiptUnavailable as err:
        status, note = "review", f"not checked automatically: {err}"

    if status == "rejected":
        raise HTTPException(422, f"This payment can't be accepted: {note}.")
    payment = TelebirrPayment(
        receipt_no=receipt_no, user_id=user.id, plan=body.plan, amount=price, status=status, note=note,
        payer_name=receipt.payer_name if receipt else None,
        paid_amount=(receipt.settled or receipt.total) if receipt else None,
    )
    if status == "paid":
        grant(session, user, body.plan, f"pay:tb:{receipt_no}", now)
        payment.decided_at = now
    session.add(payment)
    try:
        session.commit()
    except IntegrityError:  # the same number sent twice at once
        session.rollback()
        raise HTTPException(409, "This transaction number has already been used")
    session.refresh(user)
    return telebirr_out(payment, user)


def _check_again(session, payment: TelebirrPayment, user: User, fetch) -> TelebirrOut:
    """The same person enters a number that is still waiting: read the receipt again and confirm it if it passes.
    Only an admin turns a waiting payment down."""
    try:
        receipt = fetch(payment.receipt_no)
        status, note = judge(receipt, payment.receipt_no, payment.amount, _aware(payment.created_at))
    except (ReceiptNotFound, ReceiptUnavailable):
        return telebirr_out(payment, user)
    if status == "paid":
        locked = session.scalar(select(User).where(User.id == user.id).with_for_update())
        session.refresh(payment)
        if payment.status == "review":
            now = _now()
            grant(session, locked, payment.plan, f"pay:tb:{payment.receipt_no}", now)
            payment.status, payment.note, payment.decided_at = "paid", "checked again against the Telebirr receipt", now
            payment.payer_name = receipt.payer_name or payment.payer_name
            payment.paid_amount = receipt.settled or receipt.total or payment.paid_amount
            session.commit()
        session.refresh(user)
    return telebirr_out(payment, user)


@router.get("/billing/telebirr", response_model=list[TelebirrOut])
def my_telebirr_payments(user: UserDep, session: SessionDep):
    rows = session.scalars(select(TelebirrPayment).where(TelebirrPayment.user_id == user.id)
                           .order_by(TelebirrPayment.created_at.desc()).limit(50))
    return [telebirr_out(p) for p in rows]


# --- admin ------------------------------------------------------------------------------------------------------


def admin_user(user: UserDep) -> User:
    if user.email.lower() not in get_settings().admin_email_set():
        raise HTTPException(403, "Only an admin can do this")
    return user


AdminDep = Annotated[User, Depends(admin_user)]


@router.get("/admin/telebirr", response_model=list[TelebirrOut])
def all_telebirr_payments(_: AdminDep, session: SessionDep):
    rows = session.execute(select(TelebirrPayment, User.email).join(User, User.id == TelebirrPayment.user_id)
                           .order_by(TelebirrPayment.created_at.desc()).limit(200))
    return [telebirr_out(p, email=email) for p, email in rows]


class Decision(BaseModel):
    approve: bool


@router.post("/admin/telebirr/{payment_id}", response_model=TelebirrOut)
def decide(payment_id: int, body: Decision, _: AdminDep, session: SessionDep):
    payment = session.get(TelebirrPayment, payment_id)
    if payment is None:
        raise HTTPException(404, "Payment not found")
    if payment.status != "review":
        raise HTTPException(409, f"This payment is already {payment.status}")
    user = session.scalar(select(User).where(User.id == payment.user_id).with_for_update())
    now = _now()
    if body.approve:
        grant(session, user, payment.plan, f"pay:tb:{payment.receipt_no}", now)
        payment.status, payment.note = "paid", "approved by an admin"
    else:
        payment.status, payment.note = "rejected", "rejected by an admin"
    payment.decided_at = now
    session.commit()
    return telebirr_out(payment, email=user.email)
