from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.asset import Asset
from app.models.base import Base

MAINTENANCE_TYPE_VALUES = ("inspection", "preventive", "repair")
MAINTENANCE_STATUS_VALUES = ("open", "in_progress", "completed", "cancelled")


class MaintenanceRecord(Base):
    """One maintenance record per issue/inspection.

    Business rules enforced around it (see ADR 0007):
    - at most ONE active (open/in_progress) record per asset — guarded both by
      a service check and by the partial unique index
      ux_maintenance_one_active_per_asset;
    - repairs with `requires_downtime` move the asset to under_maintenance and
      store the pre-downtime status in status_before_downtime so cancel can
      restore it explicitly;
    - completion requires action_taken + outcome and, when downtime was
      applied, an explicitly chosen final asset status.
    """

    __tablename__ = "maintenance_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    reported_issue: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    diagnosis: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    action_taken: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    opened_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    follow_up_due_on: Mapped[Date | None] = mapped_column(Date, nullable=True)
    # Money is stored as integer minor units (1/100 of the major unit for all
    # supported currencies, including IDR) — never floating point.
    cost_minor_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status_before_downtime: Mapped[str | None] = mapped_column(String(20), nullable=True)

    asset: Mapped[Asset] = relationship(lazy="joined")

    __table_args__ = (
        CheckConstraint(
            "type IN ('inspection','preventive','repair')",
            name="ck_maintenance_records_type",
        ),
        CheckConstraint(
            "status IN ('open','in_progress','completed','cancelled')",
            name="ck_maintenance_records_status",
        ),
        CheckConstraint(
            "cost_minor_units IS NULL OR cost_minor_units >= 0",
            name="ck_maintenance_records_cost_nonneg",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= opened_at",
            name="ck_maintenance_records_completed_not_before_opened",
        ),
        CheckConstraint(
            "currency IS NULL OR length(currency) = 3",
            name="ck_maintenance_records_currency_length",
        ),
        CheckConstraint(
            "status_before_downtime IS NULL OR "
            "status_before_downtime IN ('available','in_use','under_maintenance','retired')",
            name="ck_maintenance_records_status_before_downtime",
        ),
        Index("ix_maintenance_records_asset_id", "asset_id"),
        Index("ix_maintenance_records_status", "status"),
        Index("ix_maintenance_records_type", "type"),
        Index("ix_maintenance_records_opened_at", "opened_at"),
    )
