"""CSV import for assets: parse, validate, sign previews, commit atomically.

API shape (ADR 0010): the CSV file is the RAW request body (Content-Type
text/csv) instead of multipart/form-data. This keeps the dependency set
minimal (no python-multipart) and makes preview/commit symmetric: both
endpoints receive the exact bytes, which is what the preview token signs.

Policy (owner decision, ADR 0001/0010):
- Import creates NEW assets only, always with status 'available'. Status
  changes, assignments, and retirement cannot be imported.
- Unknown Location/Custodian names are auto-created and flagged as 'new' in
  the preview (all-or-nothing commit).
- Preview NEVER writes to the database.
- Commit re-parses and re-validates everything, verifies the preview token
  signature against the received bytes, and inserts in ONE transaction. If
  the database changed between preview and commit (e.g. a duplicate asset
  tag appeared), the whole commit is rejected with a clean rollback.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import BusinessError
from app.models import Asset, Custodian, Location
from app.services import audit_service
from app.text_utils import (
    ASSET_TAG_RE,
    clean_optional_text,
    collapse_whitespace,
    normalize_asset_tag,
)

TEMPLATE_COLUMNS = [
    "asset_tag",
    "name",
    "category",
    "manufacturer",
    "model",
    "serial_number",
    "specifications",
    "location",
    "custodian",
    "condition",
    "purchase_date",
    "warranty_expires_on",
    "next_maintenance_due_on",
    "notes",
]
REQUIRED_COLUMNS = ("asset_tag", "name", "category", "location")
CONDITION_VALUES = ("good", "fair", "poor", "unknown")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

FIELD_LIMITS = {
    "name": 200,
    "category": 100,
    "manufacturer": 120,
    "model": 120,
    "serial_number": 120,
    "specifications": 2000,
    "notes": 2000,
}

MAX_PREVIEW_ROWS_IN_RESPONSE = 200


# --------------------------------------------------------------------- types


@dataclass
class ImportRow:
    row_number: int
    echo: dict
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    data: dict | None = None
    location_action: str = "none"  # existing | new | none
    custodian_action: str = "none"  # existing | new | none

    @property
    def valid(self) -> bool:
        return not self.errors and self.data is not None


@dataclass
class ImportPlan:
    file_sha256: str
    rows: list[ImportRow]
    error_count: int
    warning_count: int
    valid_rows: list[dict]
    new_location_names: list[str]
    new_custodian_names: list[str]


# -------------------------------------------------------------------- parse


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")  # tolerate an Excel BOM
    except UnicodeDecodeError as exc:
        raise BusinessError(
            "unsupported_encoding",
            "The file is not valid UTF-8. Re-save it as UTF-8 CSV.",
            422,
        ) from exc


def _parse_csv(content: bytes) -> list[list[str]]:
    text = _decode(content)
    reader = csv.reader(io.StringIO(text, newline=""))
    rows = list(reader)
    while rows and all(not cell.strip() for cell in rows[-1]):
        rows.pop()  # drop trailing blank lines (common in spreadsheet exports)
    if not rows:
        raise BusinessError(
            "csv_empty",
            "The file contains no header row and no data rows.",
            422,
        )
    return rows


def _validate_header(header: list[str]) -> list[str]:
    columns = [cell.strip().lower() for cell in header]
    missing = [column for column in REQUIRED_COLUMNS if column not in columns]
    unknown = [cell for cell in columns if cell and cell not in TEMPLATE_COLUMNS]
    if missing or unknown:
        raise BusinessError(
            "csv_header_invalid",
            "The CSV header does not match the template. Download the template "
            "and keep its column names exactly.",
            422,
            {"missing_columns": missing, "unknown_columns": unknown},
        )
    return columns


def _parse_date(value: str, field_label: str, errors: list[str]) -> date | None:
    if not DATE_RE.match(value):
        errors.append(f"{field_label}: use the YYYY-MM-DD date format.")
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.append(f"{field_label}: '{value}' is not a real calendar date.")
        return None


def _resolve_location(session: Session, name: str) -> tuple[int | None, str]:
    location = session.scalars(
        select(Location).where(func.lower(Location.name) == name.lower()).limit(1)
    ).first()
    if location is not None:
        return location.id, "existing"
    return None, "new"


def _resolve_custodian(session: Session, name: str) -> tuple[int | None, str, list[str]]:
    matches = session.scalars(
        select(Custodian)
        .where(func.lower(Custodian.display_name) == name.lower(), Custodian.active.is_(True))
        .order_by(Custodian.id)
    ).all()
    warnings: list[str] = []
    if not matches:
        return None, "new", warnings
    if len(matches) > 1:
        warnings.append(
            f"Multiple active custodians are named '{name}'; the first record "
            f"(id {matches[0].id}) is used."
        )
    return matches[0].id, "existing", warnings


def build_import_plan(session: Session, content: bytes, *, max_rows: int) -> ImportPlan:
    """Parse and validate the whole file. Structural failures raise
    BusinessError; row-level problems are collected per row."""
    file_sha256 = hashlib.sha256(content).hexdigest()
    raw_rows = _parse_csv(content)
    columns = _validate_header(raw_rows[0])

    data_rows = raw_rows[1:]
    if not data_rows:
        raise BusinessError(
            "csv_empty",
            "The file has a header but no data rows.",
            422,
        )
    if len(data_rows) > max_rows:
        raise BusinessError(
            "too_many_rows",
            f"The file contains {len(data_rows)} data rows; the maximum is {max_rows}.",
            422,
            {"max_rows": max_rows},
        )

    rows: list[ImportRow] = []
    seen_tags: dict[str, int] = {}
    seen_serials: set[str] = set()
    error_count = 0
    warning_count = 0
    valid_rows: list[dict] = []
    new_locations: list[str] = []
    new_custodians: list[str] = []

    for index, raw in enumerate(data_rows):
        row_number = index + 2  # header is row 1
        padded = list(raw) + [""] * (len(columns) - len(raw))
        values = dict(zip(columns, padded, strict=False))
        row = ImportRow(
            row_number=row_number,
            echo={
                "asset_tag": values.get("asset_tag", ""),
                "name": values.get("name", ""),
                "category": values.get("category", ""),
                "location": values.get("location", ""),
                "custodian": values.get("custodian", ""),
            },
        )
        _validate_row(session, values, row, seen_tags, seen_serials)

        error_count += len(row.errors)
        warning_count += len(row.warnings)
        if row.valid:
            valid_rows.append(row.data)
            if row.location_action == "new":
                name = row.data["location_name"]
                if name.lower() not in [n.lower() for n in new_locations]:
                    new_locations.append(name)
            if row.custodian_action == "new":
                name = row.data["custodian_name"]
                if name.lower() not in [n.lower() for n in new_custodians]:
                    new_custodians.append(name)
        rows.append(row)

    return ImportPlan(
        file_sha256=file_sha256,
        rows=rows,
        error_count=error_count,
        warning_count=warning_count,
        valid_rows=valid_rows,
        new_location_names=new_locations,
        new_custodian_names=new_custodians,
    )


def _validate_row(
    session: Session,
    values: dict[str, str],
    row: ImportRow,
    seen_tags: dict[str, int],
    seen_serials: set[str],
) -> None:
    errors = row.errors

    # --- required text -----------------------------------------------------
    tag_raw = values.get("asset_tag", "")
    tag = normalize_asset_tag(tag_raw) if tag_raw else ""
    if not tag:
        errors.append("asset_tag: is required.")
    elif not ASSET_TAG_RE.match(tag):
        errors.append(
            "asset_tag: only letters, digits, single spaces, dots, dashes, "
            "underscores and slashes are allowed (max 64 characters)."
        )
    elif tag in seen_tags:
        errors.append(f"asset_tag: duplicate within the file (first used at row {seen_tags[tag]}).")
    elif session.scalar(select(Asset.id).where(Asset.asset_tag == tag)) is not None:
        errors.append("asset_tag: an asset with this tag already exists.")
    else:
        seen_tags[tag] = row.row_number

    name = collapse_whitespace(values.get("name", ""))
    if not name:
        errors.append("name: is required.")
    elif len(name) > FIELD_LIMITS["name"]:
        errors.append(f"name: keep it at {FIELD_LIMITS['name']} characters or fewer.")

    category = collapse_whitespace(values.get("category", ""))
    if not category:
        errors.append("category: is required.")
    elif len(category) > FIELD_LIMITS["category"]:
        errors.append(f"category: keep it at {FIELD_LIMITS['category']} characters or fewer.")

    location_name = collapse_whitespace(values.get("location", ""))
    if not location_name:
        errors.append("location: is required.")

    # --- optional text ------------------------------------------------------
    cleaned: dict[str, str | None] = {}
    for field_name, limit in FIELD_LIMITS.items():
        if field_name in ("name", "category"):
            continue
        value = clean_optional_text(values.get(field_name))
        if value is not None and len(value) > limit:
            errors.append(f"{field_name}: keep it at {limit} characters or fewer.")
        cleaned[field_name] = value

    serial = cleaned.get("serial_number")
    if serial and serial.lower() in seen_serials:
        row.warnings.append("serial_number: this serial appears more than once in the file.")
    if serial:
        seen_serials.add(serial.lower())

    # --- condition ----------------------------------------------------------
    condition_raw = clean_optional_text(values.get("condition")) or "unknown"
    condition = condition_raw.lower()
    if condition not in CONDITION_VALUES:
        errors.append(f"condition: '{condition_raw}' is not one of good/fair/poor/unknown.")

    # --- dates --------------------------------------------------------------
    purchase_date = None
    warranty_date = None
    maintenance_due = None
    if values.get("purchase_date", "").strip():
        purchase_date = _parse_date(values["purchase_date"].strip(), "purchase_date", errors)
    if values.get("warranty_expires_on", "").strip():
        warranty_date = _parse_date(
            values["warranty_expires_on"].strip(), "warranty_expires_on", errors
        )
    if values.get("next_maintenance_due_on", "").strip():
        maintenance_due = _parse_date(
            values["next_maintenance_due_on"].strip(), "next_maintenance_due_on", errors
        )
    if purchase_date is not None and warranty_date is not None and warranty_date < purchase_date:
        errors.append("warranty_expires_on: cannot be earlier than purchase_date.")

    # --- reference resolution ----------------------------------------------
    location_id: int | None = None
    custodian_id: int | None = None
    if location_name:
        location_id, row.location_action = _resolve_location(session, location_name)
    custodian_name = clean_optional_text(values.get("custodian"))
    if custodian_name:
        custodian_id, row.custodian_action, ref_warnings = _resolve_custodian(
            session, custodian_name
        )
        row.warnings.extend(ref_warnings)

    if not errors:
        row.data = {
            "asset_tag": tag,
            "name": name,
            "category": category,
            "manufacturer": cleaned.get("manufacturer"),
            "model": cleaned.get("model"),
            "serial_number": serial,
            "specifications": cleaned.get("specifications"),
            "location_id": location_id,
            "location_name": location_name,
            "custodian_id": custodian_id,
            "custodian_name": custodian_name,
            "condition": condition,
            "purchase_date": purchase_date,
            "warranty_expires_on": warranty_date,
            "next_maintenance_due_on": maintenance_due,
            "notes": cleaned.get("notes"),
        }


# -------------------------------------------------------------------- token


def sign_preview_token(file_sha256: str, secret: str) -> str:
    signature = hmac.new(secret.encode(), file_sha256.encode(), hashlib.sha256).hexdigest()
    return f"v1:{file_sha256}:{signature}"


def verify_preview_token(token: str | None, file_sha256: str, secret: str) -> None:
    expected = sign_preview_token(file_sha256, secret)
    if not token:
        raise BusinessError(
            "preview_token_required",
            "Send the X-Preview-Token header returned by the preview call.",
            422,
        )
    if not hmac.compare_digest(token, expected):
        raise BusinessError(
            "preview_token_invalid",
            "The preview token does not match the uploaded file. Run the preview "
            "again for this exact file and commit its token.",
            409,
        )


# ------------------------------------------------------------------- output


def preview_payload(plan: ImportPlan) -> dict:
    def row_payload(row: ImportRow) -> dict:
        return {
            "row_number": row.row_number,
            "result": "valid" if row.valid else "invalid",
            "errors": row.errors,
            "warnings": row.warnings,
            "asset_tag": row.echo["asset_tag"],
            "name": row.echo["name"],
            "category": row.echo["category"],
            "location": row.echo["location"],
            "location_action": row.location_action,
            "custodian": row.echo["custodian"],
            "custodian_action": row.custodian_action,
        }

    shown = plan.rows[:MAX_PREVIEW_ROWS_IN_RESPONSE]
    return {
        "summary": {
            "total_rows": len(plan.rows),
            "valid": len(plan.valid_rows),
            "invalid": sum(1 for row in plan.rows if not row.valid),
            "warning_count": plan.warning_count,
            "new_locations": plan.new_location_names,
            "new_custodians": plan.new_custodian_names,
        },
        "rows": [row_payload(row) for row in shown],
        "rows_truncated": len(plan.rows) > MAX_PREVIEW_ROWS_IN_RESPONSE,
        "preview_token": None,  # filled by the API layer (needs the secret)
        "file_sha256": plan.file_sha256,
    }


# ------------------------------------------------------------------- commit


def execute_import(
    session: Session,
    plan: ImportPlan,
    *,
    request_id: str,
    actor_label: str,
) -> dict:
    """Create everything in ONE transaction (the caller commits atomically).

    Assumes the plan has zero invalid rows; the endpoint enforces that. Any
    constraint violation (e.g. a tag created after the preview) rolls back
    the whole plan and raises a clean import_conflict.
    """
    location_ids: dict[str, int] = {}
    custodian_ids: dict[str, int] = {}
    asset_ids: list[int] = []
    try:
        for name in plan.new_location_names:
            existing_id, action = _resolve_location(session, name)
            if action == "existing":
                location_ids[name.lower()] = existing_id
                continue
            location = Location(name=name, description="Created by CSV import")
            session.add(location)
            session.flush()
            audit_service.record_event(
                session,
                entity_type="location",
                entity_id=location.id,
                action="location.created",
                after={"name": location.name, "source": "csv_import"},
                request_id=request_id,
                actor_label=actor_label,
            )
            location_ids[name.lower()] = location.id

        for name in plan.new_custodian_names:
            existing_id, action, _ = _resolve_custodian(session, name)
            if action == "existing":
                custodian_ids[name.lower()] = existing_id
                continue
            custodian = Custodian(display_name=name, department=None, active=True)
            session.add(custodian)
            session.flush()
            audit_service.record_event(
                session,
                entity_type="custodian",
                entity_id=custodian.id,
                action="custodian.created",
                after={"display_name": custodian.display_name, "source": "csv_import"},
                request_id=request_id,
                actor_label=actor_label,
            )
            custodian_ids[name.lower()] = custodian.id

        for data in plan.valid_rows:
            location_id = data["location_id"] or location_ids[data["location_name"].lower()]
            custodian_id = data["custodian_id"]
            if custodian_id is None and data["custodian_name"]:
                custodian_id = custodian_ids[data["custodian_name"].lower()]
            asset = Asset(
                asset_tag=data["asset_tag"],
                name=data["name"],
                category=data["category"],
                manufacturer=data["manufacturer"],
                model=data["model"],
                serial_number=data["serial_number"],
                specifications=data["specifications"],
                location_id=location_id,
                custodian_id=custodian_id,
                status="available",
                condition=data["condition"],
                purchase_date=data["purchase_date"],
                warranty_expires_on=data["warranty_expires_on"],
                next_maintenance_due_on=data["next_maintenance_due_on"],
                notes=data["notes"],
                version=1,
            )
            session.add(asset)
            session.flush()
            audit_service.record_event(
                session,
                entity_type="asset",
                entity_id=asset.id,
                action="asset.imported",
                after={
                    "asset_tag": asset.asset_tag,
                    "name": asset.name,
                    "location_id": asset.location_id,
                    "custodian_id": asset.custodian_id,
                    "status": asset.status,
                    "source": "csv_import",
                    "file_sha256": plan.file_sha256[:16],
                },
                request_id=request_id,
                actor_label=actor_label,
            )
            asset_ids.append(asset.id)
        session.flush()
    except IntegrityError as exc:
        # A constraint fired mid-import (e.g. a duplicate tag appeared after
        # the preview): roll the WHOLE plan back and report a clean conflict.
        session.rollback()
        raise BusinessError(
            "import_conflict",
            "The database changed between preview and commit; the import was "
            "rejected completely (all-or-nothing). Run a new preview.",
            409,
        ) from exc

    return {
        "created_assets": len(asset_ids),
        "created_locations": len(location_ids),
        "created_custodians": len(custodian_ids),
        "asset_ids": asset_ids,
        "file_sha256": plan.file_sha256,
    }
