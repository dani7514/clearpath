import re
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
SAMPLES_DIR = BACKEND_DIR.parent / "data" / "samples"
DEMO_RESULTS = BACKEND_DIR.parent / "data" / "demo" / "results.json"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://clearpath:clearpath@localhost:5432/clearpath"
    upload_dir: Path = BACKEND_DIR / "uploads"
    max_upload_mb: int = 15
    cors_origins: list[str] = ["http://localhost:3000"]
    # Any local port, so the dev server works when Next.js moves to 3001, 3002, ...
    cors_origin_regex: str | None = r"http://(localhost|127\.0\.0\.1)(:\d+)?"

    # Public demo: accept only the fictional sample invoices (their files are checked byte for byte), and
    # reuse the AI results of an earlier upload of the same sample instead of calling the model again.
    demo_mode: bool = False
    samples_dir: Path = SAMPLES_DIR
    demo_results: Path = DEMO_RESULTS  # AI results for the samples, computed once and replayed

    # "claude" for real documents; "gemini" (free tier) for testing with sample documents only.
    extraction_provider: Literal["claude", "gemini"] = "claude"

    anthropic_api_key: SecretStr | None = None
    extraction_model: str = "claude-opus-5-5"
    extraction_effort: str = "medium"

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_models: list[str] = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

    # Live shipment tracking through ShipsGo. Registering a number costs one ShipsGo credit; reading it again is free.
    # Off unless LIVE_TRACKING=true, and capped per day so public visitors cannot spend all the credits.
    shipsgo_api_token: SecretStr | None = None
    shipsgo_base_url: str = "https://api.shipsgo.com/v2"  # changed only to test against a fake ShipsGo
    live_tracking: bool = False
    live_tracking_daily_limit: int = 5
    live_tracking_refresh_hours: float = 3.0

    # Accounts. Google sign-in is offered only when a client id is set (Google Cloud console, OAuth web client).
    google_client_id: str | None = None
    trial_days: int = 14
    # Check the day's exchange rates when an estimate is made (Ethiopian customs rate; market rate elsewhere).
    live_exchange_rates: bool = True
    # Starting a shipment (or a tracking list) needs a signed-in account with an active trial or plan.
    accounts_required: bool = True
    session_days: int = 30
    # Email (password reset links): any SMTP server. Gmail: smtp.gmail.com, port 587, your address and an app
    # password. Off until SMTP_HOST is set.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str | None = None  # e.g. "ClearPath <you@gmail.com>"; defaults to the username
    mail_relay_url: str | None = None  # Google Apps Script web app in your Gmail (docs/gmail-relay.gs)
    mail_relay_secret: SecretStr | None = None
    brevo_api_key: SecretStr | None = None  # Brevo's web API: for hosts that block mail ports (Render free)
    reset_link_minutes: int = 60

    # Paid plans through Chapa (birr or US dollars). Off until CHAPA_SECRET_KEY is set; a CHASECK_TEST- key is
    # test mode. The webhook needs the secret hash set in the Chapa dashboard.
    chapa_secret_key: SecretStr | None = None
    chapa_webhook_secret: SecretStr | None = None
    chapa_base_url: str = "https://api.chapa.co/v1"
    public_api_url: str = "http://localhost:8000"  # where Chapa calls back
    web_url: str = "http://localhost:3000"  # where Chapa sends the user back
    price_monthly_etb: Decimal = Decimal("1000")
    price_monthly_usd: Decimal = Decimal("10")
    price_yearly_etb: Decimal = Decimal("10000")
    price_yearly_usd: Decimal = Decimal("100")
    # pay per use: packs of shipment credits (one credit opens one shipment; credits don't expire)
    price_pack1_etb: Decimal = Decimal("150")
    price_pack1_usd: Decimal = Decimal("2")
    price_pack5_etb: Decimal = Decimal("600")
    price_pack5_usd: Decimal = Decimal("8")
    price_pack20_etb: Decimal = Decimal("2000")
    price_pack20_usd: Decimal = Decimal("25")
    # Telebirr transfers to the owner's own number: on when TELEBIRR_NUMBER is set. The name is the account
    # holder's name as Telebirr shows it. Admins (by email) approve payments the receipt check couldn't confirm.
    telebirr_number: str | None = None
    telebirr_name: str | None = None
    telebirr_receipt_url: str = "https://transactioninfo.ethiotelecom.et/receipt"
    admin_emails: str = ""  # one email, or several separated by commas (a JSON list works too)

    def admin_email_set(self) -> set[str]:
        return {e.strip().strip('"\'').lower() for e in re.split(r"[,;\s]+", self.admin_emails.strip("[] "))
                if "@" in e}

    @field_validator("price_monthly_etb", "price_monthly_usd", "price_yearly_etb", "price_yearly_usd",
                     "price_pack1_etb", "price_pack1_usd", "price_pack5_etb", "price_pack5_usd",
                     "price_pack20_etb", "price_pack20_usd", mode="before")
    @classmethod
    def plain_price(cls, value: object) -> object:
        """Accept prices as people write them: "1,000 ETB", "ETB 1000", "$10", "1 000"."""
        if isinstance(value, str):
            cleaned = re.sub(r"(?i)etb|birr|br|usd|us\$|\$|[,\s]", "", value)
            if not re.fullmatch(r"\d+(\.\d+)?", cleaned) or Decimal(cleaned) <= 0:
                raise ValueError(f"write the price as a number, e.g. 1000 (got {value!r})")
            return cleaned
        return value

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str) -> str:
        """Hosts give postgres:// or postgresql:// URLs; SQLAlchemy needs the driver named."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
