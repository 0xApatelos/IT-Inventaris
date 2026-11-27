"""Audit event writer + global list reader.

Events are appended to the SAME session/transaction as the business change,
so a rollback of the operation also rolls back its audit trail. `before` and
`after` hold only the relevant fields (JSON-encoded), never full row dumps or
request payloads.

Limits (ADR 0009): application-level trace, not anti-tamper; `actor_label` is
a display label, not a verified identity.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.time_utils import utcnow

DEFAULT_ACTOR = "local-operator"

# Every action the application writes (ADR 0012). The API exposes this list as
# a Literal allowlist, so a new action must be added here AND to the API type —
# deliberate: the audit contract stays explicit.
AUDIT_ACTIONS: tuple[str, ...] = (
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
)


def _encode(data: dict[str, Any] | None) -> str | None:
    if data is None:
        return None
    return json.dumps(data, default=str, sort_keys=True)


def record_event(
    session: Session,
    *,
    entity_type: str,
    entity_id: int,
    action: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    request_id: str | None = None,
    actor_label: str | None = None,
) -> None:
    session.add(
        AuditEvent(
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            before=_encode(before),
            after=_encode(after),
            actor_label=(actor_label or DEFAULT_ACTOR)[:120],
            occurred_at=utcnow(),
            request_id=request_id[:64] if request_id else None,
        )
    )


def serialize_event(event: AuditEvent) -> dict:
    def _decode(raw: str | None) -> dict | None:
        if raw is None:
            return None
        try:
            parsed = json.loads(raw)
        except ValueError:
            return None
        return parsed if isinstance(parsed, dict) else None

    return {
        "id": event.id,
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "action": event.action,
        "before": _decode(event.before),
        "after": _decode(event.after),
        "actor_label": event.actor_label,
        "occurred_at": event.occurred_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "request_id": event.request_id,
    }


def list_events(
    session: Session,
    *,
    entity_type: str | None,
    entity_id: int | None,
    action: str | None,
    page: int,
    page_size: int,
) -> dict:
    """Global audit list, newest first (ADR 0012).

    `entity_id` is only meaningful together with `entity_type` — the API layer
    rejects the incomplete combination before calling this.
    """
    filters = []
    if entity_type:
        filters.append(AuditEvent.entity_type == entity_type)
    if entity_id is not None:
        filters.append(AuditEvent.entity_id == entity_id)
    if action:
        filters.append(AuditEvent.action == action)

    total = session.scalar(select(func.count()).select_from(AuditEvent).where(*filters)) or 0
    total_pages = max(1, -(-total // page_size))

    stmt = (
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    events = session.scalars(stmt).all()
    return {
        "items": [serialize_event(event) for event in events],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
    }
