"""Pytest fixtures providing isolated temporary SQLite databases and Flask clients."""

from __future__ import annotations

from pathlib import Path
import secrets
import pytest

from app import create_app
from config import Config
from database import DatabaseManager, initialize_schema
from database.seed import seed_database


@pytest.fixture()
def isolated_app(tmp_path: Path):
    db_file = tmp_path / "test_railreserve.db"

    class IsolatedTestConfig(Config):
        TESTING = True
        ENV = "testing"
        SECRET_KEY = secrets.token_hex(32)
        DB_PATH = db_file
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file.as_posix()}"
        WTF_CSRF_ENABLED = False

    app = create_app(IsolatedTestConfig, auto_seed=False)
    services = app.extensions["services"]
    seed_database(services.db, include_sample_history=False)
    yield app


@pytest.fixture()
def seeded_app(tmp_path: Path):
    db_file = tmp_path / "test_seeded.db"

    class SeededTestConfig(Config):
        TESTING = True
        ENV = "testing"
        SECRET_KEY = secrets.token_hex(32)
        DB_PATH = db_file
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file.as_posix()}"
        WTF_CSRF_ENABLED = False

    app = create_app(SeededTestConfig, auto_seed=True)
    yield app


@pytest.fixture()
def csrf_app(tmp_path: Path):
    db_file = tmp_path / "test_csrf.db"

    class CsrfTestConfig(Config):
        TESTING = True
        ENV = "testing"
        SECRET_KEY = secrets.token_hex(32)
        DB_PATH = db_file
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file.as_posix()}"
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfTestConfig, auto_seed=False)
    seed_database(app.extensions["services"].db, include_sample_history=False)
    yield app
