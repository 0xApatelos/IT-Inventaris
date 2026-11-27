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
    """The operator label for audit rows.

    Priority: the verified session username set by the auth middleware
    (request.state.actor_label, ADR 0014); otherwise the configured display
    label (bootstrap mode). A label is only a verified identity when it came
    from the signed session cookie.
    """
    from_state = getattr(request.state, "actor_label", None)
    if from_state:
        return from_state
    return getattr(request.app.state.settings, "operator_label", "local-operator")
