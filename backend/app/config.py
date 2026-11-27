"""Application settings loaded from environment variables.

The MVP is a local single-operator application. No secrets are required; the
only configuration values are the SQLite database path and the log level.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app.text_utils import collapse_whitespace

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "app.db"

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}


@dataclass(frozen=True)
class Settings:
    db_path: str
    log_level: str = "INFO"
    default_page_size: int = 20
    max_page_size: int = 100
    # Display-only label for audit rows. Without authentication this is NOT a
    # verified operator identity (documented in ADR 0009).
    operator_label: str = "local-operator"
    # CSV import limits (ADR 0010).
    max_import_bytes: int = 1_000_000
    max_import_rows: int = 1000
    # Operator session lifetime in hours (ADR 0014). Restarting the backend
    # invalidates sessions regardless of this value (per-process secret).
    session_ttl_hours: int = 12


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, ""))
    except ValueError:
        return default


def load_settings() -> Settings:
    db_path = os.environ.get("APP_DB_PATH", str(DEFAULT_DB_PATH))
    log_level = os.environ.get("APP_LOG_LEVEL", "INFO").upper()
    if log_level not in VALID_LOG_LEVELS:
        log_level = "INFO"
    operator_label = (
        collapse_whitespace(os.environ.get("APP_OPERATOR_LABEL", "")) or "local-operator"
    )
    return Settings(
        db_path=db_path,
        log_level=log_level,
        operator_label=operator_label[:120],
        max_import_bytes=_env_int("APP_MAX_IMPORT_BYTES", 1_000_000),
        max_import_rows=_env_int("APP_MAX_IMPORT_ROWS", 1000),
        session_ttl_hours=max(1, _env_int("APP_SESSION_TTL_HOURS", 12)),
    )
