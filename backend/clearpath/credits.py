"""Shipment credits: pay per use. One credit opens one shipment (invoice reading or typed-in goods, then the
estimate, permits, PDF and tracking for it); recalculating and editing the same shipment stay free.

The balance is the sum of a ledger, so nothing is ever overwritten. Each entry has a unique ref ("pay:<id>" for a
purchase, "ship:<id>" for a use), which makes granting and charging idempotent.
"""

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from clearpath.config import get_settings
from clearpath.models import CreditEntry, ShipmentOwner, User

PERIOD_DAYS = {"monthly": 30, "yearly": 365}
PACKS = {"pack1": 1, "pack5": 5, "pack20": 20}
PRODUCTS = ("pack1", "pack5", "pack20", "monthly", "yearly")
NAMES = {"pack1": "1 shipment", "pack5": "5 shipments", "pack20": "20 shipments", "monthly": "Monthly",
         "yearly": "Yearly"}


def balance(session: Session, user_id: str) -> int:
    return int(session.scalar(select(func.coalesce(func.sum(CreditEntry.delta), 0))
                              .where(CreditEntry.user_id == user_id)) or 0)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def grant(session: Session, user: User, product: str, ref: str, now: datetime) -> None:
    """Give the user what they paid for: credits for a pack, time for a plan (added after what they have)."""
    if product in PACKS:
        if session.scalar(select(CreditEntry).where(CreditEntry.ref == ref)) is None:
            session.add(CreditEntry(user_id=user.id, delta=PACKS[product], reason="purchase", ref=ref))
        return
    start = max([now, _aware(user.trial_ends_at)] + ([_aware(user.paid_until)] if user.paid_until else []))
    user.paid_until = start + timedelta(days=PERIOD_DAYS[product])


def _owner(session: Session, shipment_id: str) -> User | None:
    owner = session.get(ShipmentOwner, shipment_id)
    return session.get(User, owner.user_id) if owner else None


def _plan_running(user: User) -> bool:
    from clearpath.accounts import user_out
    return user_out(user).plan != "expired"


def _charged(session: Session, shipment_id: str) -> bool:
    return session.scalar(select(CreditEntry).where(CreditEntry.ref == f"ship:{shipment_id}")) is not None


def check_can_use(session: Session, shipment_id: str) -> None:
    """Before reading an invoice: the owner needs a running trial or plan, a credit, or to have paid already."""
    if not get_settings().accounts_required:
        return
    user = _owner(session, shipment_id)
    if user is None or _plan_running(user) or _charged(session, shipment_id):
        return
    if balance(session, user.id) <= 0:
        raise HTTPException(402, "You have no shipment credits left. Buy credits or choose a plan on your Account page.")


def charge_shipment(session: Session, shipment_id: str) -> None:
    """After the invoice was read (or goods typed in): spend one credit, once per shipment, unless a plan runs."""
    if not get_settings().accounts_required:
        return
    user = _owner(session, shipment_id)
    if user is None or _plan_running(user) or _charged(session, shipment_id):
        return
    if balance(session, user.id) <= 0:
        raise HTTPException(402, "You have no shipment credits left. Buy credits or choose a plan on your Account page.")
    session.add(CreditEntry(user_id=user.id, delta=-1, reason="shipment", ref=f"ship:{shipment_id}"))
