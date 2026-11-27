"""Idempotent execution of workflow operations.

Contract (ADR 0008):
- The client sends an `Idempotency-Key` header on mutating workflow endpoints.
- First execution: the operation runs and its response is stored under
  (key, endpoint) IN THE SAME TRANSACTION as the business changes.
- Retry with the same key, endpoint and payload: the stored response is
  replayed (`Idempotency-Replayed: true`); no business rows are duplicated.
- Same key + endpoint with a different payload: rejected with 409.
- A failed operation rolls everything back, including the key row, so the key
  is free to be reused for the corrected attempt.

Concurrency note: SQLite serializes writers; a same-key race that slips
through the pre-check is caught by the unique constraint and resolved by
re-reading (replay or mismatch).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import BusinessError
from app.models import IdempotencyKey

IDEMPOTENCY_HEADER = "Idempotency-Key"
MAX_KEY_LENGTH = 200

# (status_code, response_body) produced by the wrapped operation.
ProduceFn = Callable[[Session], tuple[int, dict[str, Any]]]


def extract_idempotency_key(request: Request) -> str:
    raw = request.headers.get(IDEMPOTENCY_HEADER, "")
    key = raw.strip()
    if not key:
        raise BusinessError(
            "idempotency_key_required",
            f"This operation requires the {IDEMPOTENCY_HEADER} header.",
            422,
        )
    if len(key) > MAX_KEY_LENGTH:
        raise BusinessError(
            "idempotency_key_too_long",
            f"The {IDEMPOTENCY_HEADER} header must be at most {MAX_KEY_LENGTH} characters.",
            422,
        )
    return key


def _payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def execute_idempotent(
    session: Session,
    *,
    key: str,
    endpoint: str,
    payload: dict[str, Any],
    produce: ProduceFn,
) -> tuple[dict[str, Any], int, bool]:
    """Run `produce` or replay its stored result.

    `produce(session)` performs all business writes (flushes are fine) and
    returns (status_code, response_dict); it must NOT commit. This function
    commits the operation + key row atomically.
    """
    payload_hash = _payload_hash(payload)

    existing = session.scalar(
        select(IdempotencyKey).where(IdempotencyKey.key == key, IdempotencyKey.endpoint == endpoint)
    )
    if existing is not None:
        return _replay(existing, payload_hash)

    status_code, body = produce(session)
    session.add(
        IdempotencyKey(
            key=key,
            endpoint=endpoint,
            payload_hash=payload_hash,
            response_status=status_code,
            response_body=json.dumps(body, default=str),
        )
    )
    try:
        session.commit()
    except IntegrityError:
        # Lost a same-key race: re-read the stored result and replay/reject.
        session.rollback()
        existing = session.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.key == key, IdempotencyKey.endpoint == endpoint
            )
        )
        if existing is None:
            raise BusinessError(
                "idempotency_conflict",
                "The idempotency key could not be resolved. Retry with the same key and payload.",
                409,
            ) from None
        return _replay(existing, payload_hash)
    return body, status_code, False


def _replay(existing: IdempotencyKey, payload_hash: str) -> tuple[dict[str, Any], int, bool]:
    if existing.payload_hash != payload_hash:
        raise BusinessError(
            "idempotency_key_payload_mismatch",
            "This idempotency key was already used with a different payload. "
            "Use a new key for a new operation.",
            409,
            {"endpoint": existing.endpoint},
        )
    try:
        body = json.loads(existing.response_body)
    except ValueError:
        body = {}
    return body, existing.response_status, True
