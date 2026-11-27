from __future__ import annotations

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Custodian(Base, TimestampMixin):
    """A custodian is the person responsible for an asset — not a login account.

    The MVP stores only the minimum information needed to answer
    'who is responsible for this device?'. No identity numbers or other
    personal data are requested.
    """

    __tablename__ = "custodians"

    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
