"""Engine and session factory.

SQLite pragmas are applied on *every* connection:
- foreign_keys=ON : FK constraints are enforced (off by default in SQLite).
- busy_timeout    : writers wait up to 5 s instead of failing instantly.
- journal_mode=WAL: readers do not block the single writer.

SQLite allows one writer at a time; this is documented as an MVP limitation,
not an enterprise-grade concurrency story.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker


def make_engine(db_path: str) -> Engine:
    # Local-first convenience: create the parent directory (e.g. backend/data/)
    # so SQLite can create the file. Failures still surface as real errors.
    Path(db_path).resolve().parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker:
    # expire_on_commit=False: service code builds API responses after commit
    # while the request session is still open.
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
