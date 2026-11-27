"""Maintenance workflow: create -> start -> complete | cancel.

Rules (ADR 0007):
- exactly one active (open/in_progress) record per asset (DB partial unique
  index is the final authority);
- repairs with requires_downtime move the asset to under_maintenance and store
  the pre-downtime status; inspection/preventive never change asset status;
- completion requires action_taken + outcome; when downtime was applied the
  final asset status (available/in_use) must be chosen explicitly — returning
  to in_use requires a valid active custodian;
- cancel restores the recorded pre-downtime status explicitly (documented
  recovery rule); completing/cancelling never deletes history.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.errors import BusinessError, field_error
from app.models import Asset, Custodian, MaintenanceRecord
from app.schemas.common import iso_date, iso_z
from app.schemas.workflow import MaintenanceCompletePayload, MaintenanceCreatePayload
from app.services import audit_service, workflow_service
from app.time_utils import utcnow

SORT_COLUMNS = {
    "opened_at": MaintenanceRecord.opened_at,
    "status": MaintenanceRecord.status,
    "type": MaintenanceRecord.type,
    "follow_up_due_on": MaintenanceRecord.follow_up_due_on,
}


def validate_completion_time(opened_at: datetime, completed_at: datetime) -> None:
    """Completion must not precede opening (also enforced by a CHECK constraint)."""
    if completed_at < opened_at:
        raise BusinessError(
            "maintenance_completion_time_invalid",
            "The completion time cannot be earlier than the opening time.",
            422,
        )


def _validate_cost_pair(payload_dict: dict, fields_set: set[str]) -> None:
    has_cost = (
        fields_set & {"cost_minor_units"} and payload_dict.get("cost_minor_units") is not None
    )
    has_currency = fields_set & {"currency"} and payload_dict.get("currency") is not None
    if has_cost != has_currency:
        raise BusinessError(
            "cost_currency_pair_required",
            "cost_minor_units and currency must be provided together.",
            422,
            {
                "field_errors": [
                    {
                        "field": "cost_minor_units",
                        "message": "Provide both cost_minor_units and currency.",
                    },
                    {"field": "currency", "message": "Provide both cost_minor_units and currency."},
                ]
            },
        )


def serialize_maintenance(record: MaintenanceRecord) -> dict:
    asset = record.asset
    return {
        "id": record.id,
        "asset": {
            "id": asset.id,
            "asset_tag": asset.asset_tag,
            "name": asset.name,
            "status": asset.status,
            "custodian_display_name": asset.custodian.display_name if asset.custodian else None,
        },
        "type": record.type,
        "status": record.status,
        "summary": record.summary,
        "reported_issue": record.reported_issue,
        "diagnosis": record.diagnosis,
        "action_taken": record.action_taken,
        "outcome": record.outcome,
        "opened_at": iso_z(record.opened_at),
        "completed_at": iso_z(record.completed_at),
        "follow_up_due_on": iso_date(record.follow_up_due_on),
        "cost_minor_units": record.cost_minor_units,
        "currency": record.currency,
        "notes": record.notes,
        "downtime_applied": record.status_before_downtime is not None,
        "status_before_downtime": record.status_before_downtime,
    }


def _get_record(session: Session, record_id: int) -> MaintenanceRecord:
    stmt = (
        select(MaintenanceRecord)
        .options(joinedload(MaintenanceRecord.asset).joinedload(Asset.custodian))
        .where(MaintenanceRecord.id == record_id)
    )
    record = session.scalars(stmt).unique().one_or_none()
    if record is None:
        raise BusinessError("maintenance_not_found", "Maintenance record not found.", 404)
    return record


def _conditional_update_status(
    session: Session, record_id: int, expected_status: tuple[str, ...], values: dict
) -> None:
    result = session.execute(
        update(MaintenanceRecord)
        .where(MaintenanceRecord.id == record_id, MaintenanceRecord.status.in_(expected_status))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        raise BusinessError(
            "maintenance_state_changed",
            "The maintenance record changed concurrently. Reload and retry.",
            409,
        )
    # Keep the identity map consistent with the Core UPDATE (see
    # workflow_service.apply_asset_state).
    session.expire_all()


# ------------------------------------------------------------------- create


def create_maintenance(
    session: Session,
    *,
    asset_id: int,
    payload: MaintenanceCreatePayload,
    request_id: str,
    actor_label: str,
) -> MaintenanceRecord:
    _validate_cost_pair(payload.model_dump(), payload.model_fields_set)
    if payload.requires_downtime and payload.type != "repair":
        raise field_error(
            "downtime_not_applicable",
            "The submitted data is invalid.",
            "requires_downtime",
            "Only repairs may require downtime.",
        )

    asset = session.get(Asset, asset_id)
    if asset is None:
        raise BusinessError("asset_not_found", "Asset not found.", 404)
    if asset.status == "retired":
        raise BusinessError(
            "asset_retired_readonly",
            "Retired assets are read-only in the normal workflow.",
            409,
        )
    workflow_service.assert_no_active_maintenance(session, asset_id)

    record = MaintenanceRecord(
        asset_id=asset_id,
        type=payload.type,
        summary=payload.summary,
        reported_issue=payload.reported_issue,
        diagnosis=payload.diagnosis,
        status="open",
        opened_at=utcnow(),
        follow_up_due_on=payload.follow_up_due_on,
        cost_minor_units=payload.cost_minor_units,
        currency=payload.currency,
        notes=payload.notes,
    )
    downtime_applied = payload.requires_downtime
    if downtime_applied:
        # Stored before the first flush: apply_asset_state below expires the
        # session, and unflushed attribute changes would be discarded.
        record.status_before_downtime = asset.status
    session.add(record)
    session.flush()  # assign record.id for history/audit rows

    if downtime_applied:
        # Captured BEFORE apply_asset_state: that call expires the session, so
        # re-reading asset.status afterwards would return the NEW value.
        previous_status = asset.status
        workflow_service.apply_asset_state(
            session,
            asset_id=asset_id,
            expected_version=asset.version,
            expected_status=asset.status,
            new_status="under_maintenance",
        )
        workflow_service.write_status_history(
            session,
            asset_id=asset_id,
            previous_status=previous_status,
            new_status="under_maintenance",
            reason=payload.summary,
        )
        audit_service.record_event(
            session,
            entity_type="asset",
            entity_id=asset_id,
            action="asset.status_changed",
            before={"status": previous_status},
            after={"status": "under_maintenance"},
            request_id=request_id,
            actor_label=actor_label,
        )

    audit_service.record_event(
        session,
        entity_type="maintenance",
        entity_id=record.id,
        action="maintenance.created",
        after={
            "id": record.id,
            "asset_id": asset_id,
            "type": record.type,
            "summary": record.summary,
            "requires_downtime": payload.requires_downtime,
        },
        request_id=request_id,
        actor_label=actor_label,
    )
    return record


# -------------------------------------------------------------------- start


def start_maintenance(
    session: Session,
    *,
    record_id: int,
    request_id: str,
    actor_label: str,
) -> MaintenanceRecord:
    record = _get_record(session, record_id)
    if record.status != "open":
        raise BusinessError(
            "maintenance_not_open",
            "Only open maintenance records can be started.",
            409,
            {"status": record.status},
        )
    _conditional_update_status(session, record_id, ("open",), {"status": "in_progress"})
    audit_service.record_event(
        session,
        entity_type="maintenance",
        entity_id=record_id,
        action="maintenance.started",
        before={"status": "open"},
        after={"status": "in_progress"},
        request_id=request_id,
        actor_label=actor_label,
    )
    return _get_record(session, record_id)


# ----------------------------------------------------------------- complete


def complete_maintenance(
    session: Session,
    *,
    record_id: int,
    payload: MaintenanceCompletePayload,
    request_id: str,
    actor_label: str,
) -> MaintenanceRecord:
    record = _get_record(session, record_id)
    if record.status == "open":
        raise BusinessError(
            "maintenance_not_started",
            "Start the maintenance record before completing it.",
            409,
        )
    if record.status != "in_progress":
        raise BusinessError(
            "maintenance_not_active",
            "Only in-progress maintenance records can be completed.",
            409,
            {"status": record.status},
        )

    fields_set = set(payload.model_fields_set)
    values: dict = {
        "action_taken": payload.action_taken,
        "outcome": payload.outcome,
        "status": "completed",
        "completed_at": utcnow(),
    }
    if "diagnosis" in fields_set:
        values["diagnosis"] = payload.diagnosis
    if "notes" in fields_set:
        values["notes"] = payload.notes
    if "follow_up_due_on" in fields_set:
        values["follow_up_due_on"] = payload.follow_up_due_on
    if "cost_minor_units" in fields_set or "currency" in fields_set:
        _validate_cost_pair(payload.model_dump(), fields_set)
        values["cost_minor_units"] = payload.cost_minor_units
        values["currency"] = payload.currency

    validate_completion_time(record.opened_at, values["completed_at"])

    asset = record.asset
    downtime = record.status_before_downtime is not None
    if downtime:
        if payload.final_asset_status is None:
            raise field_error(
                "final_status_required",
                "The submitted data is invalid.",
                "final_asset_status",
                "Choose the final asset status (available or in_use) when the repair "
                "took the asset out of service.",
            )
        if payload.final_asset_status == "in_use":
            custodian = asset.custodian
            if custodian is None or not custodian.active:
                raise field_error(
                    "invalid_final_status",
                    "The submitted data is invalid.",
                    "final_asset_status",
                    "Returning the asset to in_use requires an active custodian.",
                )

    _conditional_update_status(session, record_id, ("in_progress",), values)
    if downtime:
        workflow_service.apply_asset_state(
            session,
            asset_id=asset.id,
            expected_version=asset.version,
            expected_status="under_maintenance",
            new_status=payload.final_asset_status,
        )
        workflow_service.write_status_history(
            session,
            asset_id=asset.id,
            previous_status="under_maintenance",
            new_status=payload.final_asset_status,
            reason=f"Maintenance #{record_id} completed: {payload.outcome}"[:500],
        )
        audit_service.record_event(
            session,
            entity_type="asset",
            entity_id=asset.id,
            action="asset.status_changed",
            before={"status": "under_maintenance"},
            after={"status": payload.final_asset_status},
            request_id=request_id,
            actor_label=actor_label,
        )
    audit_service.record_event(
        session,
        entity_type="maintenance",
        entity_id=record_id,
        action="maintenance.completed",
        before={"status": "in_progress"},
        after={
            "status": "completed",
            "outcome": payload.outcome,
            "final_asset_status": payload.final_asset_status,
        },
        request_id=request_id,
        actor_label=actor_label,
    )
    return _get_record(session, record_id)


# ------------------------------------------------------------------- cancel


def cancel_maintenance(
    session: Session,
    *,
    record_id: int,
    reason: str,
    request_id: str,
    actor_label: str,
) -> MaintenanceRecord:
    record = _get_record(session, record_id)
    if record.status not in ("open", "in_progress"):
        raise BusinessError(
            "maintenance_already_closed",
            "Only open or in-progress maintenance records can be cancelled.",
            409,
            {"status": record.status},
        )

    _conditional_update_status(session, record_id, ("open", "in_progress"), {"status": "cancelled"})

    asset = record.asset
    downtime = record.status_before_downtime is not None
    if downtime:
        restore_status = record.status_before_downtime
        if restore_status == "in_use":
            custodian = asset.custodian
            if custodian is None or not custodian.active:
                raise BusinessError(
                    "restore_blocked",
                    "Cannot restore the asset to in_use: the custodian is missing or "
                    "inactive. Handle the assignment manually.",
                    409,
                )
        workflow_service.apply_asset_state(
            session,
            asset_id=asset.id,
            expected_version=asset.version,
            expected_status="under_maintenance",
            new_status=restore_status,
        )
        workflow_service.write_status_history(
            session,
            asset_id=asset.id,
            previous_status="under_maintenance",
            new_status=restore_status,
            reason=f"Maintenance #{record_id} cancelled: {reason}"[:500],
        )
        audit_service.record_event(
            session,
            entity_type="asset",
            entity_id=asset.id,
            action="asset.status_changed",
            before={"status": "under_maintenance"},
            after={"status": restore_status},
            request_id=request_id,
            actor_label=actor_label,
        )
    audit_service.record_event(
        session,
        entity_type="maintenance",
        entity_id=record_id,
        action="maintenance.cancelled",
        before={"status": record.status},
        after={"status": "cancelled", "reason": reason},
        request_id=request_id,
        actor_label=actor_label,
    )
    return _get_record(session, record_id)


# --------------------------------------------------------------------- list


def list_maintenance(
    session: Session,
    *,
    status: str | None,
    type: str | None,  # noqa: A002 - API parameter name
    q: str | None,
    sort: str,
    order: str,
    page: int,
    page_size: int,
) -> dict:
    from app.text_utils import like_escape

    filters = []
    if status:
        filters.append(MaintenanceRecord.status == status)
    if type:
        filters.append(MaintenanceRecord.type == type)
    if q:
        pattern = f"%{like_escape(q)}%"
        filters.append(
            MaintenanceRecord.summary.like(pattern, escape="\\")
            | Asset.asset_tag.like(pattern, escape="\\")
            | Asset.name.like(pattern, escape="\\")
        )

    total = (
        session.scalar(
            select(func.count())
            .select_from(MaintenanceRecord)
            .join(Asset, Asset.id == MaintenanceRecord.asset_id)
            .where(*filters)
        )
        or 0
    )
    total_pages = max(1, -(-total // page_size))

    order_column = SORT_COLUMNS[sort]
    stmt = (
        select(MaintenanceRecord)
        .options(joinedload(MaintenanceRecord.asset).joinedload(Asset.custodian))
        .join(Asset, Asset.id == MaintenanceRecord.asset_id)
        .where(*filters)
        .order_by(
            order_column.asc() if order == "asc" else order_column.desc(),
            MaintenanceRecord.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    records = session.scalars(stmt).unique().all()
    return {
        "items": [serialize_maintenance(r) for r in records],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
    }


def maintenance_counts(session: Session) -> dict:
    """Counts by status — used by the queue page and (later) the overview."""
    rows = session.execute(
        select(MaintenanceRecord.status, func.count()).group_by(MaintenanceRecord.status)
    ).all()
    counts = {status: 0 for status in ("open", "in_progress", "completed", "cancelled")}
    for status, count in rows:
        counts[status] = count
    return counts


def custodian_display(session: Session, custodian_id: int | None) -> str | None:
    if custodian_id is None:
        return None
    custodian = session.get(Custodian, custodian_id)
    return custodian.display_name if custodian else None


def _date_or_none(value: date | None) -> str | None:
    return iso_date(value)
