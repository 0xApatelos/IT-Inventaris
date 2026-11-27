from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.text_utils import clean_optional_text, collapse_whitespace


class LocationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, v: object) -> str:
        if not isinstance(v, str):
            raise ValueError("name must be a string")
        cleaned = collapse_whitespace(v)
        if not cleaned:
            raise ValueError("name must not be empty")
        return cleaned

    @field_validator("description", mode="before")
    @classmethod
    def _clean_description(cls, v: object) -> object:
        if isinstance(v, str):
            return clean_optional_text(v)
        return v


class LocationUpdate(BaseModel):
    """Absent fields stay unchanged; explicit null for description clears it."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("name", mode="before")
    @classmethod
    def _clean_name(cls, v: object) -> object:
        if v is None:
            raise ValueError("name must not be null; omit the field to leave it unchanged")
        if isinstance(v, str):
            cleaned = collapse_whitespace(v)
            if not cleaned:
                raise ValueError("name must not be empty")
            return cleaned
        return v

    @field_validator("description", mode="before")
    @classmethod
    def _clean_description(cls, v: object) -> object:
        if isinstance(v, str):
            return clean_optional_text(v)
        return v
