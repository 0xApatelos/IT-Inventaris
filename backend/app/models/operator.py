from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Operator(Base, TimestampMixin):
    """A local operator account (ADR 0014).

    Provisioned through `backend/scripts/create_operator.py` — there is no
    web registration endpoint. Passwords are stored as scrypt hashes with
    their parameters encoded in the string (never plaintext, never logged).
    A single role exists on purpose; roles/permissions are future work.
    """

    __tablename__ = "operators"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(300), nullable=False)
