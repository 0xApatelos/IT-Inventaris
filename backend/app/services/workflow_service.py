"""Operational workflows: status transitions, assignment ops, retirement.

Design (ADR 0007):
- Every asset state change goes through `apply_asset_state`, a conditional
  UPDATE (`WHERE id = ? AND version = ? AND status = ? AND custodian_id = ?`)
  so a stale read cannot overwrite changed state; rowcount 0 -> 409.
- Every workflow writes AssignmentHistory / AssetStatusHistory / AuditEvent
  rows in the same transaction (no commit here — the idempotency wrapper or
  the endpoint commits).
- Assignment operations are frozen while an asset is under_maintenance.
- Retirement requires no custodian and no active maintenance and is final.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.errors import BusinessError, field_error
from app.models import (
    Asset,
    AssetStatusHistory,
    AssignmentHistory,
    AuditEvent,
    Custodian,
    MaintenanceRecord,
)
from app.schemas.common import iso_z
from app.services import audit_service
from app.time_utils import utcnow

# The status transition matrix (docs/workflows/workflows.md).
ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "available": {"in_use", "under_maintenance", "retired"},
    "in_use": {"available", "under_maintenance", "retired"},
    "under_maintenance": {"available", "in_use", "retired"},
    "retired": set(),
}

OPERATIONAL_STATUSES = ("available", "in_use", "under_maintenance")
ACTIVE_MAINTENANCE_STATUSES = ("open", "in_progress")

# Sentinel: "do not condition on the custodian column".
_ANY = object()


def state_changed(audit_before: dict, audit_after: dict) -> bool:
    return audit_before != audit_after


def apply_asset_state(
    session: Session,
    *,
    asset_id: int,
    expected_version: int,
    expected_status: str,
    expected_custodian_id: int | None | Any = _ANY,
    new_status: str,
    new_custodian_id: int | None | Any = _ANY,
) -> None:
    """Atomically move the asset to the new state or raise 409.

    The version/status/custodian preconditions are part of the UPDATE
    statement itself, so the check and the write are one atomic operation.
    """
    conditions = [
        Asset.id == asset_id,
        Asset.version == expected_version,
        Asset.status == expected_status,
    ]
    if expected_custodian_id is not _ANY:
        conditions.append(Asset.custodian_id == expected_custodian_id)
    values: dict[str, Any] = {
        "version": Asset.version + 1,
        "updated_at": utcnow(),
    }
    if new_status != expected_status or new_status:
        values["status"] = new_status
    if new_custodian_id is not _ANY:
        values["custodian_id"] = new_custodian_id

    result = session.execute(
        update(Asset)
        .where(*conditions)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        raise BusinessError(
            "asset_state_changed",
            "The asset changed concurrently while the operation ran. "
            "Reload and retry the operation.",
            409,
        )
    # The Core UPDATE bypasses the ORM identity map; expire cached objects so
    # subsequent reads (and response serialization) see the new state.
    session.expire_all()


def write_status_history(
    session: Session,
    *,
    asset_id: int,
    previous_status: str,
    new_status: str,
    reason: str,
) -> bool:
    """Append a status history row for an actual transition; no-op otherwise."""
    if previous_status == new_status:
        return False
    if new_status not in ALLOWED_STATUS_TRANSITIONS.get(previous_status, set()):
        raise BusinessError(
            "invalid_status_transition",
            "The requested status change is not allowed by the transition matrix.",
            409,
            {"from": previous_status, "to": new_status},
        )
    session.add(
        AssetStatusHistory(
            asset_id=asset_id,
            previous_status=previous_status,
            new_status=new_status,
            reason=reason,
            changed_at=utcnow(),
        )
    )
    return True


def get_asset_or_404(session: Session, asset_id: int) -> Asset:
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise BusinessError("asset_not_found", "Asset not found.", 404)
    return asset


def validate_active_custodian(session: Session, custodian_id: int) -> Custodian:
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
    return custodian


def assert_assignment_allowed(asset: Asset) -> None:
    """Shared preconditions for assign/transfer/return."""
    if asset.status == "retired":
        raise BusinessError(
            "asset_retired_readonly",
            "Retired assets are read-only in the normal workflow.",
            409,
        )
    if asset.status == "under_maintenance":
        raise BusinessError(
            "asset_under_maintenance",
            "Assignment operations are frozen while the asset is under maintenance. "
            "Resolve the active maintenance record first.",
            409,
        )


def assert_no_active_maintenance(session: Session, asset_id: int) -> None:
    active_id = session.scalar(
        select(MaintenanceRecord.id)
        .where(MaintenanceRecord.asset_id == asset_id)
        .where(MaintenanceRecord.status.in_(ACTIVE_MAINTENANCE_STATUSES))
        .limit(1)
    )
    if active_id is not None:
        raise BusinessError(
            "maintenance_already_active",
            "This asset already has an active maintenance record.",
            409,
            {"maintenance_id": active_id},
        )


# --------------------------------------------------------------- assignment


def assign_asset(
    session: Session,
    *,
    asset_id: int,
    custodian_id: int,
    reason: str,
    request_id: str,
    actor_label: str,
) -> dict:
    asset = get_asset_or_404(session, asset_id)
    assert_assignment_allowed(asset)
    if asset.custodian_id is not None:
        raise BusinessError(
            "asset_already_assigned",
            "This asset already has a custodian. Use transfer to change it.",
            409,
            {"custodian_id": asset.custodian_id},
        )
    validate_active_custodian(session, custodian_id)

    previous_status = asset.status
    apply_asset_state(
        session,
        asset_id=asset_id,
        expected_version=asset.version,
        expected_status=asset.status,
        expected_custodian_id=None,
        new_status="in_use",
        new_custodian_id=custodian_id,
    )
    row = AssignmentHistory(
        asset_id=asset_id,
        operation="assign",
        previous_custodian_id=None,
        new_custodian_id=custodian_id,
        reason=reason,
        changed_at=utcnow(),
    )
    session.add(row)
    write_status_history(
        session,
        asset_id=asset_id,
        previous_status=previous_status,
        new_status="in_use",
        reason=reason,
    )
    audit_service.record_event(
        session,
        entity_type="asset",
        entity_id=asset_id,
        action="asset.assign",
        before={"custodian_id": None, "status": previous_status},
        after={"custodian_id": custodian_id, "status": "in_use"},
        request_id=request_id,
        actor_label=actor_label,
    )
    return _result(session, asset_id, row)


def transfer_asset(
    session: Session,
    *,
    asset_id: int,
    custodian_id: int,
    reason: str,
    request_id: str,
    actor_label: str,
) -> dict:
    asset = get_asset_or_404(session, asset_id)
    assert_assignment_allowed(asset)
    if asset.custodian_id is None:
        raise field_error(
            "asset_not_assigned",
            "This asset has no custodian to transfer from. Use assign instead.",
            "custodian_id",
            "This asset has no custodian to transfer from. Use assign instead.",
        )
    if custodian_id == asset.custodian_id:
        raise field_error(
            "same_custodian",
            "The submitted data is invalid.",
            "custodian_id",
            "The new custodian must differ from the current custodian.",
        )
    validate_active_custodian(session, custodian_id)

    previous_custodian_id = asset.custodian_id
    apply_asset_state(
        session,
        asset_id=asset_id,
        expected_version=asset.version,
        expected_status=asset.status,
        expected_custodian_id=previous_custodian_id,
        new_status=asset.status,  # transfer keeps the operational status
        new_custodian_id=custodian_id,
    )
    row = AssignmentHistory(
        asset_id=asset_id,
        operation="transfer",
        previous_custodian_id=previous_custodian_id,
        new_custodian_id=custodian_id,
        reason=reason,
        changed_at=utcnow(),
    )
    session.add(row)
    audit_service.record_event(
        session,
        entity_type="asset",
        entity_id=asset_id,
        action="asset.transfer",
        before={"custodian_id": previous_custodian_id, "status": asset.status},
        after={"custodian_id": custodian_id, "status": asset.status},
        request_id=request_id,
        actor_label=actor_label,
    )
    return _result(session, asset_id, row)


def return_asset(
    session: Session,
    *,
    asset_id: int,
    reason: str,
    request_id: str,
    actor_label: str,
) -> dict:
    asset = get_asset_or_404(session, asset_id)
    assert_assignment_allowed(asset)
    if asset.custodian_id is None:
        raise field_error(
            "asset_not_assigned",
            "This asset has no custodian to return from.",
            "custodian_id",
            "This asset has no custodian to return from.",
        )

    previous_custodian_id = asset.custodian_id
    previous_status = asset.status
    apply_asset_state(
        session,
        asset_id=asset_id,
        expected_version=asset.version,
        expected_status=asset.status,
        expected_custodian_id=previous_custodian_id,
        new_status="available",
        new_custodian_id=None,
    )
    row = AssignmentHistory(
        asset_id=asset_id,
        operation="return",
        previous_custodian_id=previous_custodian_id,
        new_custodian_id=None,
        reason=reason,
        changed_at=utcnow(),
    )
    session.add(row)
    status_changed = write_status_history(
        session,
        asset_id=asset_id,
        previous_status=previous_status,
        new_status="available",
        reason=reason,
    )
    audit_service.record_event(
        session,
        entity_type="asset",
        entity_id=asset_id,
        action="asset.return",
        before={"custodian_id": previous_custodian_id, "status": previous_status},
        after={"custodian_id": None, "status": "available"},
        request_id=request_id,
        actor_label=actor_label,
    )
    return _result(session, asset_id, row, status_changed=status_changed)


# ---------------------------------------------------------------- retirement


def retire_asset(
    session: Session,
    *,
    asset_id: int,
    reason: str,
    request_id: str,
    actor_label: str,
) -> dict:
    asset = get_asset_or_404(session, asset_id)
    if asset.status == "retired":
        raise BusinessError(
            "asset_already_retired",
            "This asset is already retired.",
            409,
        )
    if asset.custodian_id is not None:
        raise BusinessError(
            "retire_blocked_custodian",
            "The asset still has a custodian. Return the asset before retiring it.",
            409,
            {"custodian_id": asset.custodian_id},
        )
    assert_no_active_maintenance(session, asset_id)

    previous_status = asset.status
    apply_asset_state(
        session,
        asset_id=asset_id,
        expected_version=asset.version,
        expected_status=asset.status,
        expected_custodian_id=None,
        new_status="retired",
        new_custodian_id=None,
    )
    write_status_history(
        session,
        asset_id=asset_id,
        previous_status=previous_status,
        new_status="retired",
        reason=reason,
    )
    audit_service.record_event(
        session,
        entity_type="asset",
        entity_id=asset_id,
        action="asset.retire",
        before={"status": previous_status, "custodian_id": None},
        after={"status": "retired", "custodian_id": None},
        request_id=request_id,
        actor_label=actor_label,
    )
    return _result(session, asset_id, None, status_changed=True)


# ------------------------------------------------------------------ helpers


def _result(
    session: Session, asset_id: int, row: AssignmentHistory | None, status_changed: bool = True
) -> dict:
    if row is not None:
        # Persist the new history row and refresh it so the joinedload
        # custodian relationships resolve for serialization.
        session.flush()
        session.refresh(row)
    fresh = get_asset_or_404(session, asset_id)
    from app.services.asset_service import serialize_asset

    result: dict[str, Any] = {"asset": serialize_asset(fresh)}
    if row is not None:
        result["assignment"] = serialize_assignment(row)
    else:
        result["assignment"] = None
    result["status_changed"] = status_changed
    return result


def serialize_assignment(row: AssignmentHistory) -> dict:
    def _custodian_ref(custodian: Custodian | None) -> dict | None:
        if custodian is None:
            return None
        return {"id": custodian.id, "display_name": custodian.display_name}

    return {
        "id": row.id,
        "asset_id": row.asset_id,
        "operation": row.operation,
        "previous_custodian": _custodian_ref(row.previous_custodian),
        "new_custodian": _custodian_ref(row.new_custodian),
        "reason": row.reason,
        "changed_at": iso_z(row.changed_at),
    }


def serialize_status_history(row: AssetStatusHistory) -> dict:
    return {
        "id": row.id,
        "asset_id": row.asset_id,
        "previous_status": row.previous_status,
        "new_status": row.new_status,
        "reason": row.reason,
        "changed_at": iso_z(row.changed_at),
    }


def get_asset_history(session: Session, asset_id: int) -> dict:
    from app.services.maintenance_service import serialize_maintenance

    get_asset_or_404(session, asset_id)  # 404 for unknown assets

    assignments = (
        session.scalars(
            select(AssignmentHistory)
            .where(AssignmentHistory.asset_id == asset_id)
            .order_by(AssignmentHistory.changed_at.desc(), AssignmentHistory.id.desc())
        )
        .unique()
        .all()
    )
    status_rows = session.scalars(
        select(AssetStatusHistory)
        .where(AssetStatusHistory.asset_id == asset_id)
        .order_by(AssetStatusHistory.changed_at.desc(), AssetStatusHistory.id.desc())
    ).all()
    maintenance = session.scalars(
        select(MaintenanceRecord)
        .where(MaintenanceRecord.asset_id == asset_id)
        .order_by(MaintenanceRecord.opened_at.desc(), MaintenanceRecord.id.desc())
    ).all()
    audit_rows = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_type == "asset", AuditEvent.entity_id == asset_id)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(100)
    ).all()

    return {
        "assignments": [serialize_assignment(a) for a in assignments],
        "status_history": [serialize_status_history(s) for s in status_rows],
        "maintenance": [serialize_maintenance(m) for m in maintenance],
        "audit": [audit_service.serialize_event(e) for e in audit_rows],
    }


def count_active_maintenance(session: Session, asset_id: int) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(MaintenanceRecord)
            .where(
                MaintenanceRecord.asset_id == asset_id,
                MaintenanceRecord.status.in_(ACTIVE_MAINTENANCE_STATUSES),
            )
        )
        or 0
    )


# --------------------------------------------------------- bulk transfer (0015)


def _bulk_skip_reason(asset: Asset, target_custodian_id: int) -> str | None:
    """Mirror the single-transfer preconditions; None means "can transfer"."""
    if asset.status == "retired":
        return "Retired assets are read-only."
    if asset.status == "under_maintenance":
        return "Assignment operations are frozen while the asset is under maintenance."
    if asset.custodian_id is None:
        return "This asset has no custodian to transfer from. Use assign instead."
    if asset.custodian_id == target_custodian_id:
        return "Already assigned to the target custodian."
    return None


def bulk_transfer(
    session: Session,
    *,
    asset_ids: list[int],
    target_custodian_id: int,
    reason: str,
    request_id: str,
    actor_label: str,
) -> dict:
    """Move many assets to one target custodian in ONE transaction (ADR 0015).

    All-or-nothing on hard failures (unknown assets / inactive target are
    rejected BEFORE any write); assets that cannot transfer are SKIPPED with
    an explicit reason. Every transferred asset gets an assignment-history
    row and an `asset.transfer` audit event sharing this request_id — the
    existing audit action keeps the ADR 0012 contract unchanged.
    """
    validate_active_custodian(session, target_custodian_id)

    assets = session.scalars(select(Asset).where(Asset.id.in_(asset_ids))).all()
    by_id = {asset.id: asset for asset in assets}
    missing = sorted(set(asset_ids) - set(by_id))
    if missing:
        raise BusinessError(
            "unknown_assets",
            "Some of the selected assets do not exist; nothing was transferred.",
            422,
            {"missing_asset_ids": missing},
        )

    transferred: list[dict] = []
    skipped: list[dict] = []
    for asset_id in sorted(asset_ids):
        asset = by_id[asset_id]
        skip_reason = _bulk_skip_reason(asset, target_custodian_id)
        if skip_reason is not None:
            skipped.append(
                {
                    "asset_id": asset.id,
                    "asset_tag": asset.asset_tag,
                    "reason": skip_reason,
                }
            )
            continue

        previous_custodian_id = asset.custodian_id
        apply_asset_state(
            session,
            asset_id=asset.id,
            expected_version=asset.version,
            expected_status=asset.status,
            expected_custodian_id=previous_custodian_id,
            new_status=asset.status,  # transfer keeps the operational status
            new_custodian_id=target_custodian_id,
        )
        row = AssignmentHistory(
            asset_id=asset.id,
            operation="transfer",
            previous_custodian_id=previous_custodian_id,
            new_custodian_id=target_custodian_id,
            reason=reason,
            changed_at=utcnow(),
        )
        session.add(row)
        audit_service.record_event(
            session,
            entity_type="asset",
            entity_id=asset.id,
            action="asset.transfer",
            before={"custodian_id": previous_custodian_id, "status": asset.status},
            after={"custodian_id": target_custodian_id, "status": asset.status},
            request_id=request_id,
            actor_label=actor_label,
        )
        transferred.append(
            {
                "asset_id": asset.id,
                "asset_tag": asset.asset_tag,
                "previous_custodian_id": previous_custodian_id,
                "new_custodian_id": target_custodian_id,
            }
        )

    session.flush()
    return {
        "requested_count": len(asset_ids),
        "transferred_count": len(transferred),
        "skipped_count": len(skipped),
        "transferred": transferred,
        "skipped": skipped,
        "target_custodian_id": target_custodian_id,
        "reason": reason,
    }
