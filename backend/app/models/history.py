from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.custodian import Custodian

OPERATION_VALUES = ("assign", "transfer", "return")


class AssignmentHistory(Base):
    """Immutable row per assignment operation (assign / transfer / return).

    Rows are never updated or deleted — retirement keeps them intact.
    The `operation` column records which workflow wrote the row; it is an
    extension over the original field list, documented in ADR 0007.
    """

    __tablename__ = "assignment_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), nullable=False)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)
    previous_custodian_id: Mapped[int | None] = mapped_column(
        ForeignKey("custodians.id"), nullable=True
    )
    new_custodian_id: Mapped[int | None] = mapped_column(ForeignKey("custodians.id"), nullable=True)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    previous_custodian: Mapped[Custodian | None] = relationship(
        foreign_keys=[previous_custodian_id], lazy="joined"
    )
    new_custodian: Mapped[Custodian | None] = relationship(
        foreign_keys=[new_custodian_id], lazy="joined"
    )

    __table_args__ = (
        Index("ix_assignment_history_asset_id", "asset_id"),
        Index("ix_assignment_history_changed_at", "changed_at"),
    )
