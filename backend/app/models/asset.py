from __future__ import annotations

from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.custodian import Custodian
from app.models.location import Location

STATUS_VALUES = ("available", "in_use", "under_maintenance", "retired")
CONDITION_VALUES = ("good", "fair", "poor", "unknown")


class Asset(Base, TimestampMixin):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    specifications: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    custodian_id: Mapped[int | None] = mapped_column(ForeignKey("custodians.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available")
    condition: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_maintenance_due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # Optimistic-concurrency token: clients send the version they read; stale
    # updates are rejected atomically (single UPDATE ... WHERE version = ?).
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    location: Mapped[Location] = relationship(lazy="joined")
    custodian: Mapped[Custodian | None] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("asset_tag", name="uq_assets_asset_tag"),
        CheckConstraint(
            "status IN ('available','in_use','under_maintenance','retired')",
            name="ck_assets_status",
        ),
        CheckConstraint(
            "condition IN ('good','fair','poor','unknown')",
            name="ck_assets_condition",
        ),
        CheckConstraint(
            "warranty_expires_on IS NULL OR purchase_date IS NULL "
            "OR warranty_expires_on >= purchase_date",
            name="ck_assets_warranty_not_before_purchase",
        ),
    )
