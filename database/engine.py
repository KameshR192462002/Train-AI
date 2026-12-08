"""SQLAlchemy engine configuration, SQLite PRAGMA setup, and transaction helpers."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker


def create_db_engine(database_uri: str) -> Engine:
    """Create a SQLite-optimized SQLAlchemy engine with FK and concurrency pragmas."""
    if database_uri.startswith("sqlite:///"):
        db_file = Path(database_uri.replace("sqlite:///", "", 1))
        if str(db_file) != ":memory:":
            db_file.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        database_uri,
        future=True,
        connect_args={"check_same_thread": False, "timeout": 15.0},
        pool_pre_ping=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=15000;")
        cursor.close()

    return engine


class DatabaseManager:
    """Manages SQLAlchemy engine, session factory, and safe transaction scopes."""

    def __init__(self, database_uri: str) -> None:
        self.database_uri = database_uri
        self.engine = create_db_engine(database_uri)
        self.SessionLocal = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
            future=True,
        )

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        """Standard transactional session scope with automatic rollback on failure."""
        session: Session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    @contextmanager
    def immediate_transaction(self) -> Iterator[Session]:
        """Acquire a SQLite IMMEDIATE write lock up front for race-free seat allocation."""
        session: Session = self.SessionLocal()
        try:
            session.execute(text("BEGIN IMMEDIATE"))
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
