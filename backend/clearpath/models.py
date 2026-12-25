import uuid
from datetime import date, datetime, timezone

from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from clearpath.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TariffLine(Base):
    """One 8-digit line of the national tariff with its tax rates (percent)."""

    __tablename__ = "tariff_lines"

    hs_code: Mapped[str] = mapped_column(String(10), primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(10))
    duty_rate: Mapped[float] = mapped_column(Float)
    excise_rate: Mapped[float] = mapped_column(Float)
    vat_rate: Mapped[float] = mapped_column(Float)
    surtax_rate: Mapped[float] = mapped_column(Float)
    withholding_rate: Mapped[float] = mapped_column(Float)


class HsHeading(Base):
    """HS chapters (2-digit) and headings (4-digit) with their titles."""

    __tablename__ = "hs_headings"

    code: Mapped[str] = mapped_column(String(4), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    level: Mapped[int] = mapped_column(Integer)  # 2 = chapter, 4 = heading


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"

    rate_date: Mapped[date] = mapped_column(Date, primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    rate_etb: Mapped[float] = mapped_column(Float)  # birr per `per_units` units
    per_units: Mapped[float] = mapped_column(Float, default=1)


class Shipment(Base):
    """One import a user wants to clear; holds its uploaded documents."""

    __tablename__ = "shipments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    reference: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    documents: Mapped[list["Document"]] = relationship(
        back_populates="shipment", cascade="all, delete-orphan", order_by="Document.uploaded_at"
    )
    destination_row: Mapped["ShipmentDestination | None"] = relationship(cascade="all, delete-orphan", lazy="joined")

    @property
    def destination(self) -> str:
        """ISO country code of the country the goods are imported into (Ethiopia unless chosen)."""
        return self.destination_row.country if self.destination_row else "ET"


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # invoice, packing_list, bill_of_lading, other
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(500))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    shipment: Mapped[Shipment] = relationship(back_populates="documents")


class Extraction(Base):
    """Latest structured data extracted from a document (one row per document)."""

    __tablename__ = "extractions"

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    model: Mapped[str] = mapped_column(String(50))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LineClassification(Base):
    """HS classification of one extracted line item (latest run)."""

    __tablename__ = "line_classifications"

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    item_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    hs_code: Mapped[str] = mapped_column(String(10))
    model: Mapped[str] = mapped_column(String(50))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LineReview(Base):
    """HS code chosen by the user for one line item; overrides the AI suggestion."""

    __tablename__ = "line_reviews"

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    item_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    hs_code: Mapped[str] = mapped_column(String(10))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ShipmentProcess(Base):
    """How the shipment travels (sea, air or road); picks the stages of its shipping process."""

    __tablename__ = "shipment_processes"

    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(10))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ShipmentStage(Base):
    """A stage of the shipping process the user has ticked off."""

    __tablename__ = "shipment_stages"

    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), primary_key=True)
    stage_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    done_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ShipmentTracking(Base):
    """A tracking number the carrier gave for the shipment (air waybill, container or bill of lading)."""

    __tablename__ = "shipment_tracking"

    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), primary_key=True)
    number: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    carrier_id: Mapped[str | None] = mapped_column(String(30), nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LiveTracking(Base):
    """A tracking number registered with the live tracking provider, and the status last read from it."""

    __tablename__ = "live_tracking"

    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), primary_key=True)
    number: Mapped[str] = mapped_column(String(40), primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    provider_id: Mapped[str | None] = mapped_column(String(40), nullable=True)  # None until registered
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # the last LiveStatus
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry: Mapped[bool] = mapped_column(default=True)  # False: do not try again (e.g. number refused)
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DocumentFingerprint(Base):
    """SHA-256 of an uploaded file, to recognise the same file uploaded again."""

    __tablename__ = "document_fingerprints"

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)


class ShipmentDestination(Base):
    """The country a shipment is imported into, when it is not Ethiopia (kept apart from shipments so existing
    databases get it without a migration)."""

    __tablename__ = "shipment_destinations"

    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), primary_key=True)
    country: Mapped[str] = mapped_column(String(2))


class WorldTariffRate(Base):
    """A country's MFN duty rate for one 6-digit HS subheading, from WITS."""

    __tablename__ = "world_tariff_rates"

    reporter: Mapped[str] = mapped_column(String(3), primary_key=True)  # WITS reporter code
    hs6: Mapped[str] = mapped_column(String(6), primary_key=True)
    rate: Mapped[float] = mapped_column(Float)  # simple average, percent
    min_rate: Mapped[float] = mapped_column(Float)
    max_rate: Mapped[float] = mapped_column(Float)
    lines: Mapped[int] = mapped_column(Integer)
    non_ad_valorem: Mapped[int] = mapped_column(Integer)


class WorldTariffLoad(Base):
    """When a country's WITS tariff was downloaded, and for which year."""

    __tablename__ = "world_tariff_loads"

    reporter: Mapped[str] = mapped_column(String(3), primary_key=True)
    year: Mapped[int] = mapped_column(Integer)
    lines: Mapped[int] = mapped_column(Integer)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class User(Base):
    """A person with an account: email and password, Google, or both. The trial starts at sign-up."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)  # None: Google only
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    trial_ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthSession(Base):
    """A signed-in device. Only a hash of the token is kept, so a database leak gives no working sessions."""

    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ShipmentOwner(Base):
    """Who made a shipment while signed in (kept apart from shipments so existing databases need no migration)."""

    __tablename__ = "shipment_owners"

    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class Payment(Base):
    """One attempt to pay for a plan through Chapa. Applied to the user only after Chapa confirms it."""

    __tablename__ = "payments"

    tx_ref: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, paid, failed, mismatch
    chapa_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TelebirrPayment(Base):
    """A plan paid by Telebirr transfer, found by the transaction number from the SMS (each usable once)."""

    __tablename__ = "telebirr_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    receipt_no: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # the plan price asked
    status: Mapped[str] = mapped_column(String(20))  # paid, review, rejected
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    payer_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    paid_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CreditEntry(Base):
    """One line of a user's shipment-credit ledger: +n for a pack bought, -1 for a shipment opened."""

    __tablename__ = "credit_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    delta: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(20))  # purchase, shipment, admin
    ref: Mapped[str] = mapped_column(String(80), unique=True)  # pay:<id> or ship:<shipment id>
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PasswordReset(Base):
    """A one-time link to choose a new password. Only a hash of the token is kept."""

    __tablename__ = "password_resets"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
