from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label, get_db, get_request_id
from app.schemas.asset import AssetCondition, AssetCreate, AssetStatus, AssetUpdate
from app.schemas.workflow import (
    AssignPayload,
    BulkTransferPayload,
    MaintenanceCreatePayload,
    RetirePayload,
    ReturnPayload,
    TransferPayload,
)
from app.services import asset_service, idempotency_service, maintenance_service, workflow_service

router = APIRouter(prefix="/api/assets", tags=["assets"])

SortKey = Literal[
    "asset_tag",
    "name",
    "category",
    "status",
    "condition",
    "purchase_date",
    "warranty_expires_on",
    "next_maintenance_due_on",
    "created_at",
    "updated_at",
]


def _idempotent_response(body: dict, status_code: int, replayed: bool) -> JSONResponse:
    headers = {"Idempotency-Replayed": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.get("/facets")
def get_asset_facets(session: Session = Depends(get_db)) -> dict:
    """Distinct categories for the filter dropdown (bounded to 200 values)."""
    return asset_service.category_facets(session)


@router.get("")
def list_assets(
    q: str | None = Query(default=None, max_length=100),
    status: AssetStatus | None = None,
    condition: AssetCondition | None = None,
    category: str | None = Query(default=None, max_length=100),
    location_id: int | None = Query(default=None, ge=1),
    custodian_id: int | None = Query(default=None, ge=1),
    sort: SortKey = "asset_tag",
    order: Literal["asc", "desc"] = "asc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db),
) -> dict:
    return asset_service.list_assets(
        session,
        q=q,
        status=status,
        condition=condition,
        category=category,
        location_id=location_id,
        custodian_id=custodian_id,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
    )


@router.post("", status_code=201)
def create_asset(
    payload: AssetCreate,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> dict:
    asset = asset_service.create_asset(
        session,
        payload,
        request_id=get_request_id(request),
        actor_label=get_actor_label(request),
    )
    response.headers["Location"] = f"/api/assets/{asset.id}"
    return asset_service.serialize_asset(asset)


@router.get("/{asset_id}")
def get_asset(asset_id: int = Path(ge=1), session: Session = Depends(get_db)) -> dict:
    asset = asset_service.get_asset(session, asset_id)
    return asset_service.serialize_asset(asset)


@router.patch("/{asset_id}")
def update_asset(
    payload: AssetUpdate,
    request: Request,
    asset_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> dict:
    asset = asset_service.update_asset(
        session,
        asset_id,
        payload,
        request_id=get_request_id(request),
        actor_label=get_actor_label(request),
    )
    return asset_service.serialize_asset(asset)


# ------------------------------------------------- operational workflows
# All workflow endpoints require an Idempotency-Key header (ADR 0008):
# a retry after a timeout replays the stored result instead of duplicating
# the business operation.


@router.post("/{asset_id}/assign")
def assign_asset(
    payload: AssignPayload,
    request: Request,
    asset_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/assets/{asset_id}/assign"

    def produce(s: Session) -> tuple[int, dict]:
        body = workflow_service.assign_asset(
            s,
            asset_id=asset_id,
            custodian_id=payload.custodian_id,
            reason=payload.reason,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, body

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=payload.model_dump(), produce=produce
    )
    return _idempotent_response(body, status, replayed)


@router.post("/bulk-transfer")
def bulk_transfer_assets(
    payload: BulkTransferPayload,
    request: Request,
    session: Session = Depends(get_db),
) -> JSONResponse:
    """Move many assets to one target custodian in one audited transaction.

    Semantics per asset mirror the single transfer; assets that cannot
    transfer are skipped with an explicit reason. Retry-safe via the
    Idempotency-Key (the whole batch is one operation, ADR 0015).
    """
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = "POST /api/assets/bulk-transfer"
    canonical = {
        # Sorted so the same selection under any order replays, not re-runs.
        "asset_ids": sorted(payload.asset_ids),
        "target_custodian_id": payload.target_custodian_id,
        "reason": payload.reason,
    }

    def produce(s: Session) -> tuple[int, dict]:
        body = workflow_service.bulk_transfer(
            s,
            asset_ids=payload.asset_ids,
            target_custodian_id=payload.target_custodian_id,
            reason=payload.reason,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, body

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=canonical, produce=produce
    )
    return _idempotent_response(body, status, replayed)


@router.post("/{asset_id}/transfer")
def transfer_asset(
    payload: TransferPayload,
    request: Request,
    asset_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/assets/{asset_id}/transfer"

    def produce(s: Session) -> tuple[int, dict]:
        body = workflow_service.transfer_asset(
            s,
            asset_id=asset_id,
            custodian_id=payload.custodian_id,
            reason=payload.reason,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, body

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=payload.model_dump(), produce=produce
    )
    return _idempotent_response(body, status, replayed)


@router.post("/{asset_id}/return")
def return_asset(
    payload: ReturnPayload,
    request: Request,
    asset_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/assets/{asset_id}/return"

    def produce(s: Session) -> tuple[int, dict]:
        body = workflow_service.return_asset(
            s,
            asset_id=asset_id,
            reason=payload.reason,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, body

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=payload.model_dump(), produce=produce
    )
    return _idempotent_response(body, status, replayed)


@router.post("/{asset_id}/retire")
def retire_asset(
    payload: RetirePayload,
    request: Request,
    asset_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/assets/{asset_id}/retire"

    def produce(s: Session) -> tuple[int, dict]:
        body = workflow_service.retire_asset(
            s,
            asset_id=asset_id,
            reason=payload.reason,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, body

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=payload.model_dump(), produce=produce
    )
    return _idempotent_response(body, status, replayed)


@router.post("/{asset_id}/maintenance", status_code=201)
def create_maintenance(
    payload: MaintenanceCreatePayload,
    request: Request,
    asset_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> JSONResponse:
    key = idempotency_service.extract_idempotency_key(request)
    endpoint = f"POST /api/assets/{asset_id}/maintenance"

    def produce(s: Session) -> tuple[int, dict]:
        record = maintenance_service.create_maintenance(
            s,
            asset_id=asset_id,
            payload=payload,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 201, {"maintenance": maintenance_service.serialize_maintenance(record)}

    body, status, replayed = idempotency_service.execute_idempotent(
        session, key=key, endpoint=endpoint, payload=payload.model_dump(), produce=produce
    )
    return _idempotent_response(body, status, replayed)


@router.get("/{asset_id}/history")
def get_asset_history(
    asset_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> dict:
    """Assignment history, status history, maintenance records, audit events."""
    return workflow_service.get_asset_history(session, asset_id)
