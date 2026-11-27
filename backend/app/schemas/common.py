from __future__ import annotations

from datetime import date, datetime


def iso_z(value: datetime | None) -> str | None:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ") if value is not None else None


def iso_date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None
