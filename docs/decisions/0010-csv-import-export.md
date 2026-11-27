# ADR 0010 — CSV import/export design

- Status: accepted (2026-11-27)

## Context

The spec requires CSV import (template, size/row limits, header+encoding
validation, duplicate detection, preview with row numbers, no writes at
preview, all-or-nothing commit, re-validation at commit, signed preview
token) and CSV export (follows filters, formula-injection mitigation,
quoting/Unicode tests).

## Decision — import

1. **Raw-body upload, not multipart.** `POST /api/imports/assets/preview` and
   `/commit` receive the CSV as the raw request body (`Content-Type:
   text/csv`). This avoids adding `python-multipart` for one feature and
   makes preview/commit byte-symmetric: the commit receives exactly the bytes
   the preview token signs.
2. **Limits:** 1 MB (`APP_MAX_IMPORT_BYTES`) and 1000 data rows
   (`APP_MAX_IMPORT_ROWS`), enforced before parsing (413 `file_too_large`) and
   after parsing (422 `too_many_rows`).
3. **Encoding:** UTF-8 with BOM tolerated (`utf-8-sig`); anything else → 422
   `unsupported_encoding`. Structural header problems (missing required
   columns, unknown columns — including a `status` column, which import must
   not have) → 422 `csv_header_invalid`.
4. **Row validation** collects per-row errors (never first-error-aborts):
   tag normalization + charset + in-file and vs-database duplicates, required
   fields, field lengths, ISO date format, warranty ≥ purchase, condition
   enum. Blank serials become NULL; repeated serials inside the file produce
   warnings (duplicates across the database are allowed by rule).
5. **Reference policy (owner decision):** unknown Location/Custodian names
   are auto-created at commit and flagged `location (new)` / `custodian
   (new)` in the preview. Ambiguous custodian names (several active people
   with the same name) resolve to the first record with a visible warning.
6. **Preview never writes.** It returns per-row results, summary lists of
   planned new references, and a **preview token** =
   `v1:<sha256>:<HMAC-SHA256(sha256, per-process secret)>`. The token binds
   to the file content, not to client claims. The secret is random per
   process, never persisted or logged; a restart invalidates tokens (run the
   preview again).
7. **Commit** requires `X-Preview-Token` + `Idempotency-Key`. Order of
   operations is deliberate: the idempotency pre-check runs BEFORE
   re-validation, so a retry replays the stored result instead of failing on
   "tag already exists" (which would be true *because the first attempt
   succeeded*). All rejection logic (re-parse, re-validate against the
   CURRENT database, token verification) runs inside `produce`, so a failed
   attempt stores no key and stays retryable. Any constraint violation
   mid-import (e.g. a tag created after the preview) rolls back everything →
   409 `import_conflict`.
8. **Import scope:** creates new assets only, always `available`; cannot
   change existing assets, create assignments, or import retired devices.
   Audit action `asset.imported` (plus `location.created`/`custodian.created`
   with `source: csv_import`) is written per row in the same transaction.
9. **Template:** `GET /api/imports/assets/template` (header row only). A
   richer synthetic example lives in `sample-data/assets-sample.csv`.

## Decision — export

- `GET /api/exports/assets.csv` reuses the asset-list filter parameters
  (q/status/condition/category/location_id/custodian_id) and exports **all
  matching rows** ordered by tag — not the current page. The UI states this
  next to the button.
- UTF-8 **with BOM** (Excel-friendly; still valid UTF-8 elsewhere).
- **Formula injection:** any text cell starting with `=`, `+`, `-`, `@`, tab
  or CR is prefixed with an apostrophe (unit-tested; live values with leading
  tabs/newlines cannot occur because the API collapses whitespace).
- Standard CSV quoting (RFC 4180) via the stdlib `csv` writer; commas, quotes
  and (if they existed) newlines round-trip correctly — tested.
- Column names are stable and documented; no secrets exist in this system and
  none are exported.

## Consequences

- No multipart dependency; curl/smoke tests use `--data-binary`.
- Preview tokens are useless across restarts and across modified files —
  both by design: the answer to "database changed since preview" is always
  "run the preview again", never a partial import.
