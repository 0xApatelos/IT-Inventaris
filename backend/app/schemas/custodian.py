from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.text_utils import clean_optional_text, collapse_whitespace


class CustodianCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    active: bool = True

    @field_validator("display_name", "department", mode="before")
    @classmethod
    def _clean_text(cls, v: object, info) -> object:  # noqa: ANN001
        if isinstance(v, str):
            if info.field_name == "display_name":
                cleaned = collapse_whitespace(v)
                if not cleaned:
                    raise ValueError("display_name must not be empty")
                return cleaned
            return clean_optional_text(v)
        return v


class CustodianUpdate(BaseModel):
    """Absent fields stay unchanged; explicit null for department clears it.

    Deactivating a custodian (active=False) is rejected by the service layer
    while the custodian still holds assets.
    """

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    active: bool | None = None

    @field_validator("display_name", mode="before")
    @classmethod
    def _clean_display_name(cls, v: object) -> object:
        if v is None:
            raise ValueError("display_name must not be null; omit the field to leave it unchanged")
        if isinstance(v, str):
            cleaned = collapse_whitespace(v)
            if not cleaned:
                raise ValueError("display_name must not be empty")
            return cleaned
        return v

    @field_validator("department", mode="before")
    @classmethod
    def _clean_department(cls, v: object) -> object:
        if isinstance(v, str):
            return clean_optional_text(v)
        return v
