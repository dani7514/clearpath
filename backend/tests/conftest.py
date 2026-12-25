from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from clearpath.config import get_settings
from clearpath.db import get_session, init_db
from clearpath.main import create_app
from scripts.load_reference_data import load

FIXTURES = Path(__file__).parent / "fixtures" / "reference"


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch):
    """Never read backend/.env or real API keys in tests."""
    from clearpath.config import Settings

    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in ("EXTRACTION_PROVIDER", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GEMINI_MODEL", "EXTRACTION_MODEL",
                 "CHAPA_SECRET_KEY", "CHAPA_WEBHOOK_SECRET", "TELEBIRR_NUMBER", "TELEBIRR_NAME", "ADMIN_EMAILS",
                 "SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "MAIL_FROM", "BREVO_API_KEY",
                 "MAIL_RELAY_URL", "MAIL_RELAY_SECRET"):
        monkeypatch.delenv(name, raising=False)
    # Most tests are about shipments, not accounts: let them start shipments signed out.
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "false")
    monkeypatch.setenv("LIVE_EXCHANGE_RATES", "false")  # no downloads in tests: the stored rates are used
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    init_db(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        load(session, FIXTURES)
    return factory


@pytest.fixture
def client(session_factory, tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    app = create_app(run_startup=False)

    def override_session():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def knowledge_for_api():
    from clearpath.knowledge import TariffKnowledge

    return TariffKnowledge(FIXTURES)
