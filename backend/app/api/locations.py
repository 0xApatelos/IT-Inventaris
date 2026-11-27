from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label, get_db, get_request_id
from app.schemas.location import LocationCreate, LocationUpdate
from app.services import ref_service

router = APIRouter(prefix="/api/locations", tags=["locations"])


@router.get("")
def list_locations(
    q: str | None = Query(default=None, max_length=120),
    session: Session = Depends(get_db),
) -> list[dict]:
    return ref_service.list_locations(session, q=q)


@router.post("", status_code=201)
def create_location(
    payload: LocationCreate,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> dict:
    location = ref_service.create_location(
        session,
        payload,
        request_id=get_request_id(request),
        actor_label=get_actor_label(request),
    )
    response.headers["Location"] = f"/api/locations/{location.id}"
    return ref_service.serialize_location(location)


@router.patch("/{location_id}")
def update_location(
    payload: LocationUpdate,
    request: Request,
    location_id: int = Path(ge=1),
    session: Session = Depends(get_db),
) -> dict:
    location = ref_service.update_location(
        session,
        location_id,
        payload,
        request_id=get_request_id(request),
        actor_label=get_actor_label(request),
    )
    return ref_service.serialize_location(location)
