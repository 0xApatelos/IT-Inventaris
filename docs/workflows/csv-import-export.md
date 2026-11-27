# CSV import & export reference

## Import policy (summary)

- Creates **new assets only**, always with status `available`. Import cannot
  change existing assets, create assignments, or import retired devices.
- **All-or-nothing**: if one row is invalid, the commit imports nothing.
- Unknown Location/Custodian names are **auto-created** and marked `new` in
  the preview (owner decision, ADR 0001/0010).
- The preview **never writes** to the database.
- Limits: UTF-8 CSV, max 1 MB, max 1000 data rows.

## Columns

| Column | Required | Rules |
|---|---|---|
| asset_tag | ✓ | normalized (trim, collapse spaces, uppercase) before the uniqueness check; charset `^[A-Z0-9][A-Z0-9 ._/-]{0,63}$`; duplicates within the file or against the database reject the row |
| name | ✓ | max 200 chars |
| category | ✓ | max 100 chars |
| manufacturer | – | max 120 |
| model | – | max 120 |
| serial_number | – | blank becomes empty; duplicates allowed (a repeat inside the file adds a warning) |
| specifications | – | max 2000 |
| location | ✓ | matched case-insensitively to an existing location; unknown names are auto-created (marked `new`) |
| custodian | – | matched case-insensitively among ACTIVE custodians; ambiguous names use the first record with a warning; unknown names are auto-created (marked `new`) |
| condition | – | `good` / `fair` / `poor` / `unknown` (default `unknown`) |
| purchase_date | – | `YYYY-MM-DD` |
| warranty_expires_on | – | `YYYY-MM-DD`; cannot be earlier than purchase_date |
| next_maintenance_due_on | – | `YYYY-MM-DD` |
| notes | – | max 2000 |

Extra columns (e.g. `status`) are rejected — import must not carry workflow
state. Columns are mapped by name, so the column order is free, but every
required column must be present and unknown names are rejected.

## Flow

1. **Download template** — `GET /api/imports/assets/template` (header only) or
   use `sample-data/assets-sample.csv`.
2. **Preview** — `POST /api/imports/assets/preview` with the file as the raw
   body (`Content-Type: text/csv`). Returns per-row results with row numbers,
   the summary, and a signed `preview_token`. Nothing is written.
3. **Commit** — `POST /api/imports/assets/commit` with the SAME file,
   `X-Preview-Token` from the preview, and an `Idempotency-Key` header.
   Re-validates against the current database, then imports everything in one
   transaction. Retry with the same key+file is a no-op (`Idempotency-Replayed:
   true`); the same key with a different file is rejected; failures leave the
   key unused.

If the database changed between preview and commit (e.g. someone created a
tag that the file also contains), the commit is rejected completely — run a
new preview. Preview tokens are signed with a per-process secret and stop
working after a backend restart.

## Export

- `GET /api/exports/assets.csv` with the same filter parameters as the asset
  list (`q`, `status`, `condition`, `category`, `location_id`,
  `custodian_id`). Exports **all matching rows** (ordered by asset tag), not
  just the current page — the UI states this next to the button.
- UTF-8 with BOM, RFC-4180 quoting, columns:

```
id, asset_tag, name, category, manufacturer, model, serial_number,
specifications, location, custodian, custodian_department, status, condition,
purchase_date, warranty_expires_on, next_maintenance_due_on, notes, version,
created_at, updated_at
```

- **Formula-injection mitigation:** text cells starting with `=`, `+`, `-`,
  `@`, tab or CR are prefixed with an apostrophe, so spreadsheet applications
  treat them as text.

## Examples

See `sample-data/assets-sample.csv` (5 synthetic rows demonstrating quoted
values, new reference names, blank optional fields). All sample data is
fictional.
