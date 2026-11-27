# CSV import & export reference

## Import policy (summary)

Two modes, one template (ADR 0010 create / ADR 0013 update):

**Create mode** (`/api/imports/assets/preview|commit`):
- Creates **new assets only**, always with status `available`. An existing
  tag is an error. Import cannot create assignments or import retired devices.
- Unknown Location/Custodian names are **auto-created** and marked `new` in
  the preview (owner decision, ADR 0001/0010).

**Update mode** (`/api/imports/assets/updates/preview|commit`):
- Updates **existing assets** matched by `asset_tag`; a missing tag is an
  error. Empty cells leave fields unchanged — there is no clearing via CSV.
- **Workflow fields are rejected, not ignored**: a `custodian` naming a
  different active custodian is an error (use assign/transfer); `status` is
  not a template column at all; retired assets are read-only.
- **No reference-data creation**: unknown location/custodian names are row
  errors (use the create mode or the management page first).
- The preview shows a real diff (`field: from → to`) against the current
  state; no-diff rows are valid with a warning and are skipped at commit.
- The commit **recomputes the diff at commit time** (last-writer-wins, fully
  audited; the CSV carries no version column — honest limitation, ADR 0013).
  Each updated asset gets `version+1` and one `asset.updated` audit row with
  `source: csv_import`.

**Both modes**:
- **All-or-nothing**: if one row is invalid, the commit changes nothing.
- The preview **never writes** to the database.
- Preview tokens sign **mode + file hash** — a create token cannot authorize
  an update commit.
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
values, new reference names, blank optional fields) and
`sample-data/assets-updates-sample.csv` (4 rows for the update mode: model,
rename+note, condition, warranty — fill only the columns you want to change).
All sample data is fictional.
