from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://clearpath:clearpath@localhost:5432/clearpath"
    upload_dir: Path = BACKEND_DIR / "uploads"
    max_upload_mb: int = 15
    cors_origins: list[str] = ["http://localhost:3000"]

    anthropic_api_key: SecretStr | None = None
    extraction_model: str = "claude-opus-5-5"
    extraction_effort: str = "medium"


@lru_cache
def get_settings() -> Settings:
    return Settings()
