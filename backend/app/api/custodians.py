from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label, get_db, get_request_id
from app.schemas.custodian import CustodianCreate, CustodianUpdate
from app.services import ref_service

router = APIRouter(prefix="/api/custodians", tags=["custodians"])


@router.get("")
def list_custodians(
    q: str | None = Query(default=None, max_length=120),
    session: Session = Depends(get_db),
) -> list[dict]:
    return ref_service.list_custodians(session, q=q)


@router.post("", status_code=201)
def create_custodian(
    payload: CustodianCreate,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> dict:
    custodian = ref_service.create_custodian(
        session,
        payload,
        request_id=get_request_id(request),
        actor_label=get_actor_label(request),
    )
    response.headers["Location"] = f"/api/custodians/{custodian.id}"
    return ref_service.serialize_custodian(custodian)


@router.patch("/{custodian_id}")
def update_custodian(
    payload: CustodianUpdate,
    request: Request,
    custodian_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> dict:
    custodian = ref_service.update_custodian(
        session,
        custodian_id,
        payload,
        request_id=get_request_id(request),
        actor_label=get_actor_label(request),
    )
    return ref_service.serialize_custodian(custodian)
