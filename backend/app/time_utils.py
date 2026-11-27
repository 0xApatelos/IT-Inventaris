from __future__ import annotations

from datetime import UTC, date, datetime


def utcnow() -> datetime:
    """Naive UTC 'now'.

    The application stores UTC timestamps without tzinfo and serializes them
    with an explicit 'Z' suffix. Calendar dates (purchase, warranty,
    maintenance due) are date-only values without a timezone.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def iso_z(value: datetime | None) -> str | None:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ") if value is not None else None


def iso_date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None
