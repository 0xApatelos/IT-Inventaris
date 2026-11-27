"""Pydantic payloads for the operational workflow endpoints."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.text_utils import clean_optional_text, collapse_whitespace

MaintenanceType = Literal["inspection", "preventive", "repair"]
FinalAssetStatus = Literal["available", "in_use"]


def _clean_reason(v: object) -> str:
    if not isinstance(v, str):
        raise ValueError("reason must be a string")
    cleaned = collapse_whitespace(v)
    if not cleaned:
        raise ValueError("reason is required")
    return cleaned


class AssignPayload(BaseModel):
    """Assign an unassigned asset to an active custodian (asset -> in_use)."""

    model_config = ConfigDict(extra="forbid")

    custodian_id: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v: object) -> str:
        return _clean_reason(v)


class TransferPayload(BaseModel):
    """Move an assigned asset from its current custodian to a new one."""

    model_config = ConfigDict(extra="forbid")

    custodian_id: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v: object) -> str:
        return _clean_reason(v)


class ReturnPayload(BaseModel):
    """Return an assigned asset to stock (custodian cleared, -> available)."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v: object) -> str:
        return _clean_reason(v)


class RetirePayload(BaseModel):
    """Retire an asset (irreversible in the normal workflow)."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v: object) -> str:
        return _clean_reason(v)


class MaintenanceCreatePayload(BaseModel):
    """Open a maintenance record. Exactly one active record per asset."""

    model_config = ConfigDict(extra="forbid")

    type: MaintenanceType
    summary: str = Field(min_length=1, max_length=300)
    requires_downtime: bool = False
    reported_issue: str | None = Field(default=None, max_length=1000)
    diagnosis: str | None = Field(default=None, max_length=2000)
    follow_up_due_on: date | None = None
    cost_minor_units: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("summary", mode="before")
    @classmethod
    def _summary(cls, v: object) -> str:
        if not isinstance(v, str):
            raise ValueError("summary must be a string")
        cleaned = collapse_whitespace(v)
        if not cleaned:
            raise ValueError("summary must not be empty")
        return cleaned

    @field_validator("reported_issue", "diagnosis", "notes", mode="before")
    @classmethod
    def _clean_optional(cls, v: object) -> object:
        if isinstance(v, str):
            return clean_optional_text(v)
        return v


class MaintenanceCompletePayload(BaseModel):
    """Complete an in-progress record; downtime repairs choose the final status."""

    model_config = ConfigDict(extra="forbid")

    action_taken: str = Field(min_length=1, max_length=2000)
    outcome: str = Field(min_length=1, max_length=2000)
    diagnosis: str | None = Field(default=None, max_length=2000)
    final_asset_status: FinalAssetStatus | None = None
    follow_up_due_on: date | None = None
    cost_minor_units: int | None = Field(default=None, ge=0, le=1_000_000_000_000)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("action_taken", "outcome", mode="before")
    @classmethod
    def _clean_required(cls, v: object, info) -> str:  # noqa: ANN001
        if not isinstance(v, str):
            raise ValueError(f"{info.field_name} must be a string")
        cleaned = collapse_whitespace(v)
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be empty")
        return cleaned

    @field_validator("diagnosis", "notes", mode="before")
    @classmethod
    def _clean_optional(cls, v: object) -> object:
        if isinstance(v, str):
            return clean_optional_text(v)
        return v


class MaintenanceCancelPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v: object) -> str:
        return _clean_reason(v)


class BulkTransferPayload(BaseModel):
    """Move many assets to one target custodian in a single operation (ADR 0015).

    `asset_ids` are explicit (the user selects rows); the cap keeps the
    batch reviewable. Semantics per asset mirror the single transfer: assets
    that cannot transfer are SKIPPED with a reason, never silently dropped.
    """

    model_config = ConfigDict(extra="forbid")

    asset_ids: list[int] = Field(min_length=1, max_length=100)
    target_custodian_id: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("asset_ids", mode="before")
    @classmethod
    def _validate_ids(cls, v: object) -> object:
        if not isinstance(v, list):
            raise ValueError("asset_ids must be a list of asset ids")
        ids: list[int] = []
        for item in v:
            if not isinstance(item, int) or isinstance(item, bool) or item < 1:
                raise ValueError("asset_ids must be positive integers")
            ids.append(item)
        if len(set(ids)) != len(ids):
            raise ValueError("asset_ids must not contain duplicates")
        return ids

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v: object) -> str:
        return _clean_reason(v)
