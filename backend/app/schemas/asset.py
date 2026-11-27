from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.text_utils import (
    ASSET_TAG_RE,
    clean_optional_text,
    collapse_whitespace,
    normalize_asset_tag,
)

AssetStatus = Literal["available", "in_use", "under_maintenance", "retired"]
AssetCondition = Literal["good", "fair", "poor", "unknown"]


class AssetCreate(BaseModel):
    """Create payload.

    Notes on documented rules:
    - status is NOT accepted here: every new asset starts as 'available'.
      Status changes belong to operational workflows (next milestone).
    - custodian_id is accepted for initial registration of devices that
      already have an owner; the referenced custodian must exist and be active.
    - asset_tag is normalized (trimmed, whitespace collapsed, uppercased)
      before the uniqueness check; invalid characters are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    asset_tag: str = Field(max_length=64)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    manufacturer: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    specifications: str | None = Field(default=None, max_length=2000)
    location_id: int = Field(ge=1)
    custodian_id: int | None = Field(default=None, ge=1)
    condition: AssetCondition = "unknown"
    purchase_date: date | None = None
    warranty_expires_on: date | None = None
    next_maintenance_due_on: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("asset_tag", mode="before")
    @classmethod
    def _normalize_tag(cls, v: object) -> str:
        if not isinstance(v, str):
            raise ValueError("asset_tag must be a string")
        normalized = normalize_asset_tag(v)
        if not normalized:
            raise ValueError("asset_tag must not be empty")
        if not ASSET_TAG_RE.match(normalized):
            raise ValueError(
                "asset_tag may only contain letters, digits, single spaces, dots, dashes, "
                "underscores or slashes, must start with a letter or digit, max 64 characters"
            )
        return normalized

    @field_validator("name", "category", mode="before")
    @classmethod
    def _clean_required_text(cls, v: object, info) -> str:  # noqa: ANN001
        if not isinstance(v, str):
            raise ValueError(f"{info.field_name} must be a string")
        cleaned = collapse_whitespace(v)
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be empty")
        return cleaned

    @field_validator(
        "manufacturer", "model", "serial_number", "specifications", "notes", mode="before"
    )
    @classmethod
    def _clean_optional_text(cls, v: object) -> object:
        if isinstance(v, str):
            return clean_optional_text(v)
        return v


class AssetUpdate(BaseModel):
    """Patch payload for the general asset CRUD path.

    Deliberately excludes:
    - asset_tag  : tags are immutable after creation (documented decision).
    - status     : changes go through the status workflow (next milestone).
    - custodian_id: changes go through the assign/transfer/return workflow.

    Semantics: a field that is absent stays unchanged; an explicit null clears
    an optional field; an empty string is treated as 'clear' for optional text.
    The version the client read is mandatory; stale versions are rejected with
    409 version_conflict.
    """

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    manufacturer: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    specifications: str | None = Field(default=None, max_length=2000)
    location_id: int | None = Field(default=None, ge=1)
    condition: AssetCondition | None = None
    purchase_date: date | None = None
    warranty_expires_on: date | None = None
    next_maintenance_due_on: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("name", "category", "location_id", mode="before")
    @classmethod
    def _reject_null_for_required(cls, v: object, info) -> object:  # noqa: ANN001
        if v is None:
            raise ValueError(
                f"{info.field_name} must not be null; omit the field to leave it unchanged"
            )
        return v

    @field_validator("name", "category", mode="before")
    @classmethod
    def _clean_required_text(cls, v: object, info) -> object:  # noqa: ANN001
        if isinstance(v, str):
            cleaned = collapse_whitespace(v)
            if not cleaned:
                raise ValueError(f"{info.field_name} must not be empty")
            return cleaned
        return v

    @field_validator(
        "manufacturer", "model", "serial_number", "specifications", "notes", mode="before"
    )
    @classmethod
    def _clean_optional_text(cls, v: object) -> object:
        if isinstance(v, str):
            return clean_optional_text(v)
        return v
