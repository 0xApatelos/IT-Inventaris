from __future__ import annotations

from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Location(Base, TimestampMixin):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    # COLLATE NOCASE makes the unique constraint case-insensitive at the DB level.
    name: Mapped[str] = mapped_column(String(120, collation="NOCASE"), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    __table_args__ = (
        UniqueConstraint("name", name="uq_locations_name"),
        CheckConstraint("length(trim(name)) > 0", name="ck_locations_name_not_empty"),
    )
