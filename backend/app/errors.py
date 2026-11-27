"""Domain-level errors mapped to a consistent JSON error envelope.

Every non-2xx API response has the shape:
    {"error": {"code": str, "message": str, "details": object?}}
Field-level validation problems are reported in
details.field_errors = [{"field": str, "message": str}, ...]
"""

from __future__ import annotations

from typing import Any


class BusinessError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details

    def to_payload(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            error["details"] = self.details
        return {"error": error}


def field_error(
    code: str, message: str, field: str, field_message: str, status_code: int = 422
) -> BusinessError:
    """Shortcut for a single-field business validation error."""
    return BusinessError(
        code,
        message,
        status_code,
        {"field_errors": [{"field": field, "message": field_message}]},
    )
