# Screenshot gallery (evidence)

Every image in this folder is a real screenshot of the running application.
None is hand-staged or edited: the demo set is captured by a committed
script against the live demo database, and the E2E set is captured
automatically by the Playwright test run. If the UI changes, re-running the
scripts regenerates them — the screenshots cannot drift from the app.

All data shown is synthetic/fictional, created by the seed and smoke
scripts for this portfolio project.

## How these are produced

| Set | Source | Requires |
|---|---|---|
| `demo-*.png` (07 images) | `cd backend && python3 -m scripts.capture_evidence` | Backend running on `:8000` with the demo database + `demo` operator; Playwright installed (`pip install -e ".[dev,e2e]"` + `playwright install chromium`) |
| `e2e-*.png` (10 images) | `cd backend && python3 -m pytest e2e` | Same Playwright install + `npm ci` in `frontend/`; the E2E harness starts its own backend (temp SQLite) and frontend (ports 8011/5174) |

The capture script first screenshots the login page (read-only), then signs
in as the `demo` operator — writing exactly ONE `auth.login` audit event —
and captures the remaining pages in an authenticated state, which is why
the header shows "Demo Operator" in `demo-01`–`demo-06`.

---

## A. Live demo app (`demo-*`)

### demo-01 — Overview
![Overview page](demo-01-overview.png)

The dashboard: DB-computed metrics (total assets, status breakdown,
maintenance due) with the documented definitions from ADR 0011. No
client-side math — every number is a database query.

### demo-02 — Asset list
![Asset list](demo-02-asset-list.png)

Sortable, filterable table with pagination. The leading checkbox column is
the v2 bulk-transfer entry point: select rows → "Transfer selected…"
(ADR 0015). Note the signed-in chip in the header.

### demo-03 — Asset detail with history
![Asset detail](demo-03-asset-detail-history.png)

One asset's full record: location/custodian refs, status × condition, and
the history tabs — assignments, status changes, maintenance, audit events —
all written in the same transactions as the changes themselves (ADR 0009).

### demo-04 — Maintenance queue
![Maintenance queue](demo-04-maintenance-queue.png)

The follow-up view: open records with their status, plus the nav counter
badge. Completing or cancelling a record restores the asset's
pre-maintenance status (ADR 0007).

### demo-05 — CSV import
![Import page](demo-05-import.png)

Two-step import: upload → per-row preview with **no writes**, then commit
guarded by the preview token and an `Idempotency-Key` (ADR 0010/0013).
Workflow fields are rejected in import files by design.

### demo-06 — Global audit trail
![Audit trail](demo-06-audit.png)

Every recorded change across all entities, newest first, filterable by
entity type, id, and action — with the acting operator since ADR 0014.

### demo-07 — Sign-in screen
![Login page](demo-07-login.png)

The `/login` route. Operators are provisioned via the CLI
(`python -m scripts.create_operator`), not through the API. In bootstrap
mode (zero operators) writes are open; the first operator flips the app to
enforced mode (ADR 0014).

---

## B. E2E lifecycle run (`e2e-01` – `e2e-05`)

Captured by `e2e/test_lifecycle_e2e.py` — a real Chromium browser driving
the real UI through create → assign → maintenance → verify.

### e2e-01 — Locations & custodians created
![Locations and custodians](e2e-01-locations-custodians.png)

Reference data created through the UI forms before any asset exists.

### e2e-02 — Asset assigned
![Asset assigned](e2e-02-asset-assigned.png)

A newly created asset after the assign workflow: status `In use`, custodian
set, history + audit rows already present.

### e2e-03 — Maintenance completed
![Maintenance completed](e2e-03-maintenance-completed.png)

The maintenance workflow end state: record completed, asset status restored
to its pre-maintenance value.

### e2e-04 — Asset history + audit
![History and audit](e2e-04-asset-history-audit.png)

The detail page after the lifecycle: every step of the run visible in the
assignment history and audit tabs, correlated by request id.

### e2e-05 — Overview after the lifecycle
![Overview after E2E](e2e-05-overview.png)

The dashboard reflecting the throwaway database the run just populated.

---

## C. CSV update import (`e2e-06` – `e2e-08`)

Captured by `e2e/test_import_update_e2e.py` (ADR 0013).

### e2e-06 — Update preview (diff, no writes)
![Update preview](e2e-06-import-update-preview.png)

Rows matched by `asset_tag`, each showing the field-level diff that WOULD
be applied. Nothing is written during preview.

### e2e-07 — Update committed
![Update committed](e2e-07-import-update-committed.png)

The commit result: applied changes, unchanged rows skipped, one
transaction, replay-safe via the idempotency key.

### e2e-08 — Audit after the update import
![Audit after update](e2e-08-import-update-audit.png)

The audit trail showing the per-asset `asset.update` events from the
import, attributed to the signed-in operator.

---

## D. Bulk transfer (`e2e-09` – `e2e-10`)

Captured by `e2e/test_bulk_transfer_e2e.py` (ADR 0015).

### e2e-09 — Bulk transfer dialog
![Bulk transfer dialog](e2e-09-bulk-transfer-dialog.png)

Two selected assets, one target custodian, one required reason. The modal
states the semantics up front: hard failures reject the batch, anything
non-transferable is skipped with a reason.

### e2e-10 — Bulk transfer result
![Bulk transfer result](e2e-10-bulk-transfer-result.png)

The committed outcome panel: "2 transferred, 0 skipped" — with per-asset
skip reasons listed when a mixed selection is submitted. The list refreshes
from the server afterwards.
