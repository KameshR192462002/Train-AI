"""Application configuration management loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _resolve_db_path(raw_path: str | None) -> Path:
    if not raw_path:
        return BASE_DIR / "instance" / "railreserve.db"
    candidate = Path(raw_path)
    return candidate if candidate.is_absolute() else (BASE_DIR / candidate)


class Config:
    """Base application configuration without hardcoded secrets."""

    APP_NAME: str = os.getenv("RAILRESERVE_APP_NAME", "RailReserve AI")
    ENV: str = os.getenv("RAILRESERVE_ENV", "development")

    # Generated ephemerally if not supplied via environment variable
    SECRET_KEY: str = os.getenv("RAILRESERVE_SECRET_KEY") or secrets.token_hex(32)

    DB_PATH: Path = _resolve_db_path(os.getenv("RAILRESERVE_DB_PATH"))
    SQLALCHEMY_DATABASE_URI: str = f"sqlite:///{DB_PATH.as_posix()}"

    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = os.getenv("RAILRESERVE_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME: timedelta = timedelta(
        minutes=int(os.getenv("RAILRESERVE_SESSION_LIFETIME_MINUTES", "120"))
    )

    WTF_CSRF_ENABLED: bool = True
    JSON_SORT_KEYS: bool = False


class TestConfig(Config):
    """Isolated test configuration."""

    TESTING: bool = True
    ENV: str = "testing"
    SECRET_KEY: str = secrets.token_hex(32)
