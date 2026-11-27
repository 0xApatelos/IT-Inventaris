"""Overview metrics — every number is computed from the database.

Definitions (also rendered on the Overview page and documented in
docs/workflows/workflows.md):
- overdue maintenance: assets (excluding retired) whose
  next_maintenance_due_on is BEFORE today (UTC);
- due soon: due within the next 14 days including today;
- warranty expiring soon: expires within the next 30 days including today;
- warranty expired: expiry date before today (excluding retired);
- maintenance costs: SUM of cost_minor_units for COMPLETED records with a
  cost, grouped by currency — different currencies are never summed.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Asset, MaintenanceRecord
from app.schemas.common import iso_date

DUE_SOON_DAYS = 14
WARRANTY_SOON_DAYS = 30
LIST_LIMIT = 10

STATUS_ORDER = ("available", "in_use", "under_maintenance", "retired")
CONDITION_ORDER = ("good", "fair", "poor", "unknown")


def _follow_up_items(
    session: Session, *, column, low: date, high: date | None
) -> tuple[int, list[dict]]:
    conditions = [
        column.is_not(None),
        Asset.status != "retired",
        column >= low,
    ]
    if high is not None:
        conditions.append(column <= high)
    total = session.scalar(select(func.count()).select_from(Asset).where(*conditions)) or 0
    stmt = (
        select(Asset)
        .options(joinedload(Asset.location))
        .where(*conditions)
        .order_by(column.asc(), Asset.id.asc())
        .limit(LIST_LIMIT)
    )
    date_field = column.key  # next_maintenance_due_on | warranty_expires_on
    items = [
        {
            "asset_id": asset.id,
            "asset_tag": asset.asset_tag,
            "name": asset.name,
            date_field: iso_date(getattr(asset, date_field)),
        }
        for asset in session.scalars(stmt).unique().all()
    ]
    return int(total), items


def get_overview(session: Session, *, today: date | None = None) -> dict:
    today = today or utcnow_date()
    due_soon_end = today + timedelta(days=DUE_SOON_DAYS)
    warranty_soon_end = today + timedelta(days=WARRANTY_SOON_DAYS)

    status_rows = session.execute(select(Asset.status, func.count()).group_by(Asset.status)).all()
    by_status = {status: 0 for status in STATUS_ORDER}
    for status, count in status_rows:
        by_status[status] = count

    condition_rows = session.execute(
        select(Asset.condition, func.count()).group_by(Asset.condition)
    ).all()
    by_condition = {condition: 0 for condition in CONDITION_ORDER}
    for condition, count in condition_rows:
        by_condition[condition] = count

    total_assets = int(session.scalar(select(func.count()).select_from(Asset)) or 0)

    maintenance_counts_rows = session.execute(
        select(MaintenanceRecord.status, func.count()).group_by(MaintenanceRecord.status)
    ).all()
    counts = {status: 0 for status in ("open", "in_progress", "completed", "cancelled")}
    for status, count in maintenance_counts_rows:
        counts[status] = count

    overdue_count, overdue_items = _follow_up_items(
        session, column=Asset.next_maintenance_due_on, low=date.min, high=today - timedelta(days=1)
    )
    due_soon_count, due_soon_items = _follow_up_items(
        session, column=Asset.next_maintenance_due_on, low=today, high=due_soon_end
    )
    expiring_count, expiring_items = _follow_up_items(
        session, column=Asset.warranty_expires_on, low=today, high=warranty_soon_end
    )
    expired_count, _ = _follow_up_items(
        session, column=Asset.warranty_expires_on, low=date.min, high=today - timedelta(days=1)
    )

    cost_rows = session.execute(
        select(
            MaintenanceRecord.currency,
            func.sum(MaintenanceRecord.cost_minor_units),
            func.count(),
        )
        .where(
            MaintenanceRecord.status == "completed",
            MaintenanceRecord.cost_minor_units.is_not(None),
            MaintenanceRecord.currency.is_not(None),
        )
        .group_by(MaintenanceRecord.currency)
        .order_by(MaintenanceRecord.currency)
    ).all()

    return {
        "total_assets": total_assets,
        "by_status": by_status,
        "by_condition": by_condition,
        "active_maintenance": {
            "open": counts["open"],
            "in_progress": counts["in_progress"],
            "total_active": counts["open"] + counts["in_progress"],
        },
        "maintenance_follow_ups": {
            "overdue": {"count": overdue_count, "items": overdue_items},
            "due_soon": {"count": due_soon_count, "items": due_soon_items},
        },
        "warranty": {
            "expiring_soon": {"count": expiring_count, "items": expiring_items},
            "expired": expired_count,
        },
        "maintenance_costs": [
            {"currency": currency, "total_minor_units": int(total or 0), "records": count}
            for currency, total, count in cost_rows
        ],
    }


def utcnow_date() -> date:
    from app.time_utils import utcnow

    return utcnow().date()
