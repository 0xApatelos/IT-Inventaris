from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.asset import STATUS_VALUES
from app.models.base import Base


class AssetStatusHistory(Base):
    """Immutable row per actual status transition (no row for no-op states)."""

    __tablename__ = "asset_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(20), nullable=False)
    new_status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "previous_status IN ('available','in_use','under_maintenance','retired')",
            name="ck_status_history_previous",
        ),
        CheckConstraint(
            "new_status IN ('available','in_use','under_maintenance','retired')",
            name="ck_status_history_new",
        ),
        Index("ix_asset_status_history_asset_id", "asset_id"),
        Index("ix_asset_status_history_changed_at", "changed_at"),
    )


# Re-exported for readability of imports elsewhere.
_STATUS_VALUES = STATUS_VALUES
