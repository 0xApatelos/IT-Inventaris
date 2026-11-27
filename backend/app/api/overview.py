"""Operational overview endpoint — metrics computed from the database.

Metric definitions are documented in the service module, on the Overview
page, and in docs/workflows/workflows.md. The MVP ships no notifications:
follow-ups are lists inside the app only.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services import overview_service

router = APIRouter(prefix="/api/overview", tags=["overview"])


@router.get("")
def get_overview(session: Session = Depends(get_db)) -> dict:
    return overview_service.get_overview(session)
