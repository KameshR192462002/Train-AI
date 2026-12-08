"""Reliable database schema initialization and idempotent migration runner."""

from __future__ import annotations

from sqlalchemy import text
from database.engine import DatabaseManager
from database.orm_models import Base, SchemaVersionORM


CURRENT_SCHEMA_VERSION = 1


def initialize_schema(db: DatabaseManager) -> None:
    """Create all tables, constraints, and partial indexes safely."""
    Base.metadata.create_all(bind=db.engine)

    # Ensure SQLite partial unique index exists even if SQLAlchemy version alters syntax
    with db.engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS uq_active_ticket_schedule_seat
                ON tickets (schedule_id, seat_id)
                WHERE status = 'CONFIRMED';
                """
            )
        )

    with db.session_scope() as session:
        existing = session.get(SchemaVersionORM, CURRENT_SCHEMA_VERSION)
        if not existing:
            session.add(
                SchemaVersionORM(
                    version=CURRENT_SCHEMA_VERSION,
                    description="Initial normalized 16-table schema with active ticket partial unique index",
                )
            )
