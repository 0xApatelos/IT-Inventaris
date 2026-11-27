from __future__ import annotations

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class IdempotencyKey(Base, TimestampMixin):
    """Stored result of a successful workflow operation, keyed by the client's
    Idempotency-Key header scoped to the endpoint.

    - same key + endpoint + payload hash -> the stored response is replayed;
      no business data is duplicated.
    - same key + endpoint with a DIFFERENT payload hash -> rejected (409).
    - the key row is written in the SAME transaction as the business changes,
      so a rollback removes both together.
    """

    __tablename__ = "idempotency_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(120), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(nullable=False)
    response_body: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("key", "endpoint", name="uq_idempotency_keys_key_endpoint"),)
