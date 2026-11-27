"""FastAPI dependencies."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session


def get_db(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.session_factory()
    try:
        yield session
    except Exception:
        # Any unhandled failure rolls the whole request transaction back.
        session.rollback()
        raise
    finally:
        session.close()


def get_request_id(request: Request) -> str:
    """Per-request correlation id set by the HTTP middleware."""
    return getattr(request.state, "request_id", "") or ""


def get_actor_label(request: Request) -> str:
    """Display-only operator label for audit rows (not an authenticated
    identity — see ADR 0009)."""
    return getattr(request.app.state.settings, "operator_label", "local-operator")
