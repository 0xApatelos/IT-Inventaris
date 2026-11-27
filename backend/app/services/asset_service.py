"""Business logic for assets: create, update (with optimistic locking), list."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.errors import BusinessError, field_error
from app.models import Asset, Custodian, Location
from app.schemas.asset import AssetCreate, AssetUpdate
from app.schemas.common import iso_date, iso_z
from app.services import audit_service
from app.text_utils import like_escape
from app.time_utils import utcnow

# Explicit sorting allowlist; anything else is rejected with 422.
SORT_COLUMNS = {
    "asset_tag": Asset.asset_tag,
    "name": Asset.name,
    "category": Asset.category,
    "status": Asset.status,
    "condition": Asset.condition,
    "purchase_date": Asset.purchase_date,
    "warranty_expires_on": Asset.warranty_expires_on,
    "next_maintenance_due_on": Asset.next_maintenance_due_on,
    "created_at": Asset.created_at,
    "updated_at": Asset.updated_at,
}

HELD_STATUSES = ("available", "in_use", "under_maintenance")


def serialize_asset(asset: Asset) -> dict:
    custodian = asset.custodian
    return {
        "id": asset.id,
        "asset_tag": asset.asset_tag,
        "name": asset.name,
        "category": asset.category,
        "manufacturer": asset.manufacturer,
        "model": asset.model,
        "serial_number": asset.serial_number,
        "specifications": asset.specifications,
        "location": {"id": asset.location.id, "name": asset.location.name},
        "custodian_id": asset.custodian_id,
        "custodian": (
            {
                "id": custodian.id,
                "display_name": custodian.display_name,
                "department": custodian.department,
                "active": custodian.active,
            }
            if custodian
            else None
        ),
        "status": asset.status,
        "condition": asset.condition,
        "purchase_date": iso_date(asset.purchase_date),
        "warranty_expires_on": iso_date(asset.warranty_expires_on),
        "next_maintenance_due_on": iso_date(asset.next_maintenance_due_on),
        "notes": asset.notes,
        "version": asset.version,
        "created_at": iso_z(asset.created_at),
        "updated_at": iso_z(asset.updated_at),
    }


def _validate_date_range(purchase_date: date | None, warranty_expires_on: date | None) -> None:
    if (
        purchase_date is not None
        and warranty_expires_on is not None
        and warranty_expires_on < purchase_date
    ):
        raise field_error(
            "invalid_date_range",
            "The submitted data is invalid.",
            "warranty_expires_on",
            "Warranty expiry cannot be earlier than the purchase date.",
        )


def _ensure_location(session: Session, location_id: int) -> None:
    if session.get(Location, location_id) is None:
        raise field_error(
            "unknown_location",
            "The submitted data is invalid.",
            "location_id",
            "The selected location does not exist.",
        )


def _ensure_custodian(session: Session, custodian_id: int | None) -> None:
    if custodian_id is None:
        return
    custodian = session.get(Custodian, custodian_id)
    if custodian is None:
        raise field_error(
            "unknown_custodian",
            "The submitted data is invalid.",
            "custodian_id",
            "The selected custodian does not exist.",
        )
    if not custodian.active:
        raise field_error(
            "inactive_custodian",
            "The submitted data is invalid.",
            "custodian_id",
            "The selected custodian is inactive.",
        )


def create_asset(
    session: Session,
    payload: AssetCreate,
    *,
    request_id: str = "",
    actor_label: str = "local-operator",
) -> Asset:
    _validate_date_range(payload.purchase_date, payload.warranty_expires_on)
    _ensure_location(session, payload.location_id)
    _ensure_custodian(session, payload.custodian_id)

    duplicate = session.scalar(select(Asset).where(Asset.asset_tag == payload.asset_tag))
    if duplicate is not None:
        raise BusinessError(
            "asset_tag_exists",
            "An asset with this tag already exists.",
            409,
            {
                "field_errors": [
                    {"field": "asset_tag", "message": "This asset tag is already in use."}
                ]
            },
        )

    asset = Asset(**payload.model_dump(), status="available", version=1)
    session.add(asset)
    try:
        session.flush()  # assigns the id needed by the audit row
        audit_service.record_event(
            session,
            entity_type="asset",
            entity_id=asset.id,
            action="asset.created",
            after={
                "asset_tag": asset.asset_tag,
                "name": asset.name,
                "category": asset.category,
                "location_id": asset.location_id,
                "custodian_id": asset.custodian_id,
                "status": asset.status,
                "condition": asset.condition,
            },
            request_id=request_id,
            actor_label=actor_label,
        )
        session.commit()
    except IntegrityError as exc:
        # Concurrent insert with the same normalized tag (single-operator MVP:
        # unlikely, but the DB constraint is the final authority).
        session.rollback()
        raise BusinessError(
            "asset_tag_exists",
            "An asset with this tag already exists.",
            409,
            {
                "field_errors": [
                    {"field": "asset_tag", "message": "This asset tag is already in use."}
                ]
            },
        ) from exc
    return asset


def get_asset(session: Session, asset_id: int) -> Asset:
    stmt = (
        select(Asset)
        .options(joinedload(Asset.location), joinedload(Asset.custodian))
        .where(Asset.id == asset_id)
    )
    asset = session.scalars(stmt).unique().one_or_none()
    if asset is None:
        raise BusinessError("asset_not_found", "Asset not found.", 404)
    return asset


def update_asset(
    session: Session,
    asset_id: int,
    payload: AssetUpdate,
    *,
    request_id: str = "",
    actor_label: str = "local-operator",
) -> Asset:
    asset = get_asset(session, asset_id)

    if asset.status == "retired":
        raise BusinessError(
            "asset_retired_readonly",
            "Retired assets are read-only in the normal workflow.",
            409,
        )

    changed = {k: getattr(payload, k) for k in payload.model_fields_set if k != "version"}

    if "location_id" in changed:
        _ensure_location(session, changed["location_id"])

    if {"purchase_date", "warranty_expires_on"} & changed.keys():
        new_purchase = (
            changed.get("purchase_date", asset.purchase_date)
            if "purchase_date" in changed
            else asset.purchase_date
        )
        new_warranty = (
            changed["warranty_expires_on"]
            if "warranty_expires_on" in changed
            else asset.warranty_expires_on
        )
        _validate_date_range(new_purchase, new_warranty)

    if not changed:
        return asset  # no-op patch: nothing to change, version stays as-is

    # Capture the previous values of the changed fields for the audit row.
    before = {k: getattr(asset, k) for k in changed}

    # Atomic optimistic-locking check: the version comparison happens inside
    # the UPDATE statement itself, protected by SQLite's single-writer lock.
    stmt = (
        update(Asset)
        .where(Asset.id == asset_id, Asset.version == payload.version)
        .values(**changed, version=Asset.version + 1, updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    result = session.execute(stmt)
    if result.rowcount == 0:
        session.rollback()  # nothing was changed
        current = get_asset(session, asset_id)
        raise BusinessError(
            "version_conflict",
            "This asset was updated by someone else while you were editing. "
            "Reload the current data before applying your changes.",
            409,
            {"current_version": current.version, "current": serialize_asset(current)},
        )

    audit_service.record_event(
        session,
        entity_type="asset",
        entity_id=asset_id,
        action="asset.updated",
        before=before,
        after=changed,
        request_id=request_id,
        actor_label=actor_label,
    )
    session.commit()
    session.expire(asset)
    return get_asset(session, asset_id)


def asset_filters(
    *,
    q: str | None,
    status: str | None,
    condition: str | None,
    category: str | None,
    location_id: int | None,
    custodian_id: int | None,
) -> list:
    """Filter criteria shared by the list endpoint and the CSV export."""
    filters = []
    if q:
        pattern = f"%{like_escape(q)}%"
        filters.append(
            Asset.asset_tag.like(pattern, escape="\\")
            | Asset.name.like(pattern, escape="\\")
            | Asset.serial_number.like(pattern, escape="\\")
        )
    if status:
        filters.append(Asset.status == status)
    if condition:
        filters.append(Asset.condition == condition)
    if category:
        filters.append(Asset.category == category)
    if location_id:
        filters.append(Asset.location_id == location_id)
    if custodian_id:
        filters.append(Asset.custodian_id == custodian_id)
    return filters


def list_assets(
    session: Session,
    *,
    q: str | None,
    status: str | None,
    condition: str | None,
    category: str | None,
    location_id: int | None,
    custodian_id: int | None,
    sort: str,
    order: str,
    page: int,
    page_size: int,
) -> dict:
    filters = asset_filters(
        q=q,
        status=status,
        condition=condition,
        category=category,
        location_id=location_id,
        custodian_id=custodian_id,
    )

    total = session.scalar(select(func.count()).select_from(Asset).where(*filters)) or 0
    total_pages = max(1, -(-total // page_size))

    order_column = SORT_COLUMNS[sort]
    stmt = (
        select(Asset)
        .options(joinedload(Asset.location), joinedload(Asset.custodian))
        .where(*filters)
        .order_by(
            order_column.asc() if order == "asc" else order_column.desc(),
            # Stable tie-break so pagination is deterministic.
            Asset.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    assets = session.scalars(stmt).unique().all()
    return {
        "items": [serialize_asset(a) for a in assets],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
    }


def category_facets(session: Session) -> dict:
    rows = session.scalars(
        select(Asset.category).distinct().order_by(Asset.category).limit(200)
    ).all()
    return {"categories": list(rows)}
