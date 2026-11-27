from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.errors import BusinessError
from app.services import audit_service

router = APIRouter(prefix="/api/audit", tags=["audit"])

EntityType = Literal["asset", "location", "custodian", "maintenance", "operator"]

# Mirrors audit_service.AUDIT_ACTIONS — kept as an explicit Literal so the API
# contract documents exactly which actions exist (ADR 0012).
AuditAction = Literal[
    "asset.created",
    "asset.updated",
    "asset.imported",
    "asset.assign",
    "asset.transfer",
    "asset.return",
    "asset.retire",
    "asset.status_changed",
    "maintenance.created",
    "maintenance.started",
    "maintenance.completed",
    "maintenance.cancelled",
    "location.created",
    "location.updated",
    "custodian.created",
    "custodian.updated",
    "operator.created",
    "operator.password_reset",
    "auth.login",
]


@router.get("")
def list_audit_events(
    entity_type: EntityType | None = None,
    entity_id: int | None = Query(default=None, ge=1),
    action: AuditAction | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> dict:
    """Global audit trail, newest first. Read-only; no auth by scope (ADR 0001)."""
    if entity_id is not None and entity_type is None:
        raise BusinessError(
            "invalid_filter_combination",
            "entity_id requires entity_type (for example entity_type=asset&entity_id=3).",
            status_code=422,
        )
    return audit_service.list_events(
        session,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        page=page,
        page_size=page_size,
    )
