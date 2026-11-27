"""Text normalization shared by API schemas, services and (later) CSV import."""

from __future__ import annotations

import re

WHITESPACE_RUN = re.compile(r"\s+")

# Normalized asset tags: start with a letter or digit, then letters, digits,
# single spaces, dots, dashes, underscores or slashes. Max 64 chars.
ASSET_TAG_RE = re.compile(r"^[A-Z0-9][A-Z0-9 ._/-]{0,63}$")


def collapse_whitespace(value: str) -> str:
    """Trim and collapse internal whitespace runs to single spaces."""
    return WHITESPACE_RUN.sub(" ", value).strip()


def normalize_asset_tag(raw: str) -> str:
    """Asset tags are stored uppercase with collapsed whitespace.

    Uniqueness is checked against this normalized value, so 'it-001',
    ' IT-001 ' and 'IT-001' are the same tag.
    """
    return collapse_whitespace(raw).upper()


def clean_optional_text(raw: str | None) -> str | None:
    """Trim/collapse text; empty strings become None (documented rule)."""
    if raw is None:
        return None
    cleaned = collapse_whitespace(raw)
    return cleaned or None


def like_escape(value: str) -> str:
    """Escape LIKE wildcards so user search input is matched literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
