# ADR 0007 — Operational workflows: status matrix, assignment, maintenance

- Status: accepted (2026-11-27)

## Status transition matrix

| from \ to         | available | in_use | under_maintenance | retired |
| ----------------- | --------- | ------ | ----------------- | ------- |
| **available**     | —         | ✓      | ✓                 | ✓       |
| **in_use**        | ✓         | —      | ✓                 | ✓       |
| **under_maintenance** | ✓     | ✓      | —                 | ✓       |
| **retired**       | ✗         | ✗      | ✗                 | ✗       |

- Every actual transition (previous ≠ new) appends a row to
  `asset_status_history` with the reason; no-op "transitions" write nothing.
- `retired` is terminal in the normal workflow; retired assets reject PATCH,
  assignment operations, and new maintenance with `409`.
- The matrix lives in `workflow_service.ALLOWED_STATUS_TRANSITIONS` and is
  exercised by tests for every reachable and unreachable move.

## Atomicity pattern

Every asset state change goes through `apply_asset_state`: a single
conditional `UPDATE assets SET … WHERE id = ? AND version = ? AND status = ?
[AND custodian_id = ?]`. The read preconditions are re-checked inside the
statement, so a stale read cannot overwrite changed state. `rowcount == 0`
raises `409 asset_state_changed`. History rows, audit events, and the key row
(if any) are written in the SAME transaction and commit together; any failure
rolls everything back (verified by a test that crashes mid-workflow).

## Assignment operations (one atomic business operation each)

- **assign** — precondition: unassigned, not retired, not under maintenance.
  Sets the custodian (must be active) and transitions `available → in_use`.
- **transfer** — precondition: has a custodian, target differs and is active.
  Swaps the custodian, keeps the operational status.
- **return** — precondition: has a custodian. Clears the custodian and sets
  `available`. Returning a spare that was already `available` writes the
  assignment row but no status-history row (no actual transition).
- All three are frozen while the asset is `under_maintenance`
  (`409 asset_under_maintenance`): responsibility changes go through the
  repair workflow's resolution first. Inspection/preventive records do not
  change status and therefore do not freeze assignments.
- Each operation writes `assignment_history` (with `operation` — an extension
  over the original field list, so the trail distinguishes the three flows),
  the status history when applicable, and one `asset.assign/transfer/return`
  audit event.
- The asset `version` is bumped by workflows, so editors with stale forms get
  the documented 409 conflict flow.

## Retirement

- Preconditions: not already retired, **no custodian** (return first), and
  **no active maintenance**. Violations return specific 409 codes
  (`retire_blocked_custodian`, `maintenance_already_active`).
- Effects: `→ retired` (from any operational status), status history row,
  `asset.retire` audit event. Nothing is deleted; the tag is never reused.

## Maintenance workflow

- `POST /api/assets/{id}/maintenance` opens a record (`status=open`). At most
  ONE active (open/in_progress) record per asset — enforced by a service
  check and, as the final authority, a partial unique index
  `ux_maintenance_one_active_per_asset` (`WHERE status IN ('open','in_progress')`).
- `requires_downtime=true` is only valid for `repair`; it transitions the
  asset to `under_maintenance` and stores the pre-downtime status on the
  record (`status_before_downtime`) so recovery is deterministic.
- `start`: `open → in_progress` (conditional UPDATE on the record status).
- `complete`: only from `in_progress`. Requires `action_taken` and `outcome`.
  Downtime repairs additionally require an explicit final asset status
  (`available` or `in_use`); `in_use` is validated against an active
  custodian. `completed_at` is server-generated; the rule "completion ≥
  opening" is enforced by the service AND a CHECK constraint. Cost is stored
  as integer minor units (1/100 of the major unit for all supported
  currencies, including IDR) plus an ISO-4217-alpha-3 currency code; the pair
  is required together; currencies are never summed.
- `cancel`: allowed from `open` or `in_progress`. If downtime was applied,
  the asset is restored to the recorded pre-downtime status (the documented
  recovery rule) with a status history row; restoring to `in_use` requires a
  valid custodian (`409 restore_blocked` otherwise, which is unreachable
  while the deactivation rule holds — kept as a defensive guard).
- Workflow-derived reasons: status-history reasons for downtime/restore are
  derived from the record summary/outcome/cancel reason and documented here.

## Consequences

- The UI can offer every workflow action with a clear pre-state; the server
  remains the authority and returns specific error codes the UI displays.
- The smoke-test asset in the demo database (IT-SMOKE-001) exists to show a
  complete history in the UI; it is synthetic like all demo data.
