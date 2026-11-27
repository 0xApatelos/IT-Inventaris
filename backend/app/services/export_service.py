"""CSV export for assets.

- Follows the same filters as the asset list (q, status, condition, category,
  location_id, custodian_id) but exports ALL matching rows (ordered by asset
  tag), not just the current page — documented in the UI next to the button.
- UTF-8 with a leading BOM so Excel detects the encoding; the file is still
  valid UTF-8 for everything else.
- Spreadsheet formula injection is mitigated: cells whose text starts with
  '=', '+', '-', '@', a tab or a carriage return are prefixed with an
  apostrophe (documented in ADR 0010 and docs/workflows/csv-import-export.md).
- No secrets exist in this system; nothing sensitive is exported.
"""

from __future__ import annotations

import csv
import io

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Asset
from app.schemas.common import iso_date, iso_z
from app.services.asset_service import asset_filters
from app.time_utils import utcnow

EXPORT_COLUMNS = [
    "id",
    "asset_tag",
    "name",
    "category",
    "manufacturer",
    "model",
    "serial_number",
    "specifications",
    "location",
    "custodian",
    "custodian_department",
    "status",
    "condition",
    "purchase_date",
    "warranty_expires_on",
    "next_maintenance_due_on",
    "notes",
    "version",
    "created_at",
    "updated_at",
]

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def escape_csv_formula(value: str | None) -> str | None:
    """Neutralize cells that spreadsheet apps would interpret as formulas."""
    if value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def export_assets_csv(session: Session, **filters) -> bytes:
    stmt = (
        select(Asset)
        .options(joinedload(Asset.location), joinedload(Asset.custodian))
        .where(*asset_filters(**filters))
        .order_by(Asset.asset_tag.asc(), Asset.id.asc())
    )
    assets = session.scalars(stmt).unique().all()

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(EXPORT_COLUMNS)
    for asset in assets:
        writer.writerow(
            [
                escape_csv_formula(str(asset.id)),
                escape_csv_formula(asset.asset_tag),
                escape_csv_formula(asset.name),
                escape_csv_formula(asset.category),
                escape_csv_formula(asset.manufacturer),
                escape_csv_formula(asset.model),
                escape_csv_formula(asset.serial_number),
                escape_csv_formula(asset.specifications),
                escape_csv_formula(asset.location.name),
                escape_csv_formula(asset.custodian.display_name if asset.custodian else None),
                escape_csv_formula(asset.custodian.department if asset.custodian else None),
                escape_csv_formula(asset.status),
                escape_csv_formula(asset.condition),
                iso_date(asset.purchase_date),
                iso_date(asset.warranty_expires_on),
                iso_date(asset.next_maintenance_due_on),
                escape_csv_formula(asset.notes),
                str(asset.version),
                iso_z(asset.created_at),
                iso_z(asset.updated_at),
            ]
        )
    return b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8")


def export_filename() -> str:
    return f"assets-export-{utcnow().strftime('%Y%m%d')}.csv"
