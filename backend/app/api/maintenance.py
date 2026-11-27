from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label, get_db, get_request_id
from app.schemas.workflow import MaintenanceCancelPayload, MaintenanceCompletePayload
from app.services import idempotency_service, maintenance_service

router = APIRouter(prefix="/api/maintenance", tags=["maintenance"])

SortKey = Literal["opened_at", "status", "type", "follow_up_due_on"]


@router.get("")
def list_maintenance(
    status: Literal["open", "in_progress", "completed", "cancelled"] | None = None,
    type: Literal["inspection", "preventive", "repair"] | None = None,  # noqa: A002
    q: str | None = Query(default=None, max_length=100),
    sort: SortKey = "opened_at",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> dict:
    return maintenance_service.list_maintenance(
        session,
        status=status,
        type=type,
        q=q,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
    )


@router.get("/counts")
def maintenance_counts(session: Session = Depends(get_db)) -> dict:
    """Record counts per status (queue summary; overview metrics come later)."""
    return maintenance_service.maintenance_counts(session)


@router.get("/{record_id}")
def get_maintenance(
    record_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> dict:
    record = maintenance_service._get_record(session, record_id)
    return maintenance_service.serialize_maintenance(record)


def _workflow_response(body: dict, status_code: int, replayed: bool) -> JSONResponse:
    headers = {"Idempotency-Replayed": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.post("/{record_id}/start")
def start_maintenance(
    request: Request,
    record_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/maintenance/{record_id}/start"

    def produce(s: Session) -> tuple[int, dict]:
        record = maintenance_service.start_maintenance(
            s,
            record_id=record_id,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, {"maintenance": maintenance_service.serialize_maintenance(record)}

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload={}, produce=produce
    )
    return _workflow_response(body, status, replayed)


@router.post("/{record_id}/complete")
def complete_maintenance(
    payload: MaintenanceCompletePayload,
    request: Request,
    record_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/maintenance/{record_id}/complete"

    def produce(s: Session) -> tuple[int, dict]:
        record = maintenance_service.complete_maintenance(
            s,
            record_id=record_id,
            payload=payload,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, {"maintenance": maintenance_service.serialize_maintenance(record)}

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=payload.model_dump(), produce=produce
    )
    return _workflow_response(body, status, replayed)


@router.post("/{record_id}/cancel")
def cancel_maintenance(
    payload: MaintenanceCancelPayload,
    request: Request,
    record_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/maintenance/{record_id}/cancel"

    def produce(s: Session) -> tuple[int, dict]:
        record = maintenance_service.cancel_maintenance(
            s,
            record_id=record_id,
            reason=payload.reason,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, {"maintenance": maintenance_service.serialize_maintenance(record)}

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=payload.model_dump(), produce=produce
    )
    return _workflow_response(body, status, replayed)
