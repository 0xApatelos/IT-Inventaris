"""Business logic for locations and custodians (reference data)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import BusinessError, field_error
from app.models import Asset, Custodian, Location
from app.schemas.common import iso_z
from app.schemas.custodian import CustodianCreate, CustodianUpdate
from app.schemas.location import LocationCreate, LocationUpdate
from app.services import audit_service
from app.text_utils import like_escape

# Statuses that count as 'the custodian still holds this asset'. Retired assets
# keep their custodian reference for history, but no longer block deactivation.
HELD_STATUSES = ("available", "in_use", "under_maintenance")


def serialize_location(location: Location) -> dict:
    return {
        "id": location.id,
        "name": location.name,
        "description": location.description,
        "created_at": iso_z(location.created_at),
        "updated_at": iso_z(location.updated_at),
    }


def serialize_custodian(custodian: Custodian) -> dict:
    return {
        "id": custodian.id,
        "display_name": custodian.display_name,
        "department": custodian.department,
        "active": custodian.active,
        "created_at": iso_z(custodian.created_at),
        "updated_at": iso_z(custodian.updated_at),
    }


# ---------------------------------------------------------------- locations


def list_locations(session: Session, q: str | None = None) -> list[dict]:
    stmt = select(Location).order_by(Location.name).limit(200)
    if q:
        pattern = f"%{like_escape(q)}%"
        stmt = stmt.where(Location.name.like(pattern, escape="\\"))
    return [serialize_location(loc) for loc in session.scalars(stmt).all()]


def get_location(session: Session, location_id: int) -> Location:
    location = session.get(Location, location_id)
    if location is None:
        raise BusinessError("location_not_found", "Location not found.", 404)
    return location


def _location_name_conflict(session: Session, name: str, exclude_id: int | None = None) -> bool:
    stmt = select(Location).where(Location.name == name)
    if exclude_id is not None:
        stmt = stmt.where(Location.id != exclude_id)
    return session.scalar(stmt) is not None


def _name_taken_error() -> BusinessError:
    return field_error(
        "location_name_exists",
        "A location with this name already exists.",
        "name",
        "A location with this name already exists (case-insensitive).",
        409,
    )


def create_location(
    session: Session,
    payload: LocationCreate,
    *,
    request_id: str = "",
    actor_label: str = "local-operator",
) -> Location:
    if _location_name_conflict(session, payload.name):
        raise _name_taken_error()
    location = Location(name=payload.name, description=payload.description)
    session.add(location)
    try:
        session.flush()
        audit_service.record_event(
            session,
            entity_type="location",
            entity_id=location.id,
            action="location.created",
            after={"name": location.name, "description": location.description},
            request_id=request_id,
            actor_label=actor_label,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _name_taken_error() from exc
    return location


def update_location(
    session: Session,
    location_id: int,
    payload: LocationUpdate,
    *,
    request_id: str = "",
    actor_label: str = "local-operator",
) -> Location:
    location = get_location(session, location_id)
    changed = {k: getattr(payload, k) for k in payload.model_fields_set}
    if "name" in changed and _location_name_conflict(
        session, changed["name"], exclude_id=location_id
    ):
        raise _name_taken_error()
    before = {k: getattr(location, k) for k in changed}
    for key, value in changed.items():
        setattr(location, key, value)
    try:
        audit_service.record_event(
            session,
            entity_type="location",
            entity_id=location_id,
            action="location.updated",
            before=before,
            after=changed,
            request_id=request_id,
            actor_label=actor_label,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _name_taken_error() from exc
    return location


# ---------------------------------------------------------------- custodians


def list_custodians(session: Session, q: str | None = None) -> list[dict]:
    stmt = select(Custodian).order_by(Custodian.display_name).limit(200)
    if q:
        pattern = f"%{like_escape(q)}%"
        stmt = stmt.where(Custodian.display_name.like(pattern, escape="\\"))
    return [serialize_custodian(custodian) for custodian in session.scalars(stmt).all()]


def get_custodian(session: Session, custodian_id: int) -> Custodian:
    custodian = session.get(Custodian, custodian_id)
    if custodian is None:
        raise BusinessError("custodian_not_found", "Custodian not found.", 404)
    return custodian


def create_custodian(
    session: Session,
    payload: CustodianCreate,
    *,
    request_id: str = "",
    actor_label: str = "local-operator",
) -> Custodian:
    custodian = Custodian(
        display_name=payload.display_name,
        department=payload.department,
        active=payload.active,
    )
    session.add(custodian)
    session.flush()
    audit_service.record_event(
        session,
        entity_type="custodian",
        entity_id=custodian.id,
        action="custodian.created",
        after={
            "display_name": custodian.display_name,
            "department": custodian.department,
            "active": custodian.active,
        },
        request_id=request_id,
        actor_label=actor_label,
    )
    session.commit()
    return custodian


def update_custodian(
    session: Session,
    custodian_id: int,
    payload: CustodianUpdate,
    *,
    request_id: str = "",
    actor_label: str = "local-operator",
) -> Custodian:
    custodian = get_custodian(session, custodian_id)
    changed = {k: getattr(payload, k) for k in payload.model_fields_set}

    # Business rule: a custodian who still holds assets cannot be deactivated
    # until their assignments are handled (assign/transfer/return workflows).
    if changed.get("active") is False:
        held = session.scalar(
            select(func.count())
            .select_from(Asset)
            .where(Asset.custodian_id == custodian_id, Asset.status.in_(HELD_STATUSES))
        )
        if held:
            raise BusinessError(
                "custodian_has_active_assets",
                "This custodian still holds assets and cannot be deactivated until "
                "their assignments are handled.",
                409,
                {"active_asset_count": held},
            )

    before = {k: getattr(custodian, k) for k in changed}
    for key, value in changed.items():
        setattr(custodian, key, value)
    audit_service.record_event(
        session,
        entity_type="custodian",
        entity_id=custodian_id,
        action="custodian.updated",
        before=before,
        after=changed,
        request_id=request_id,
        actor_label=actor_label,
    )
    session.commit()
    return custodian
