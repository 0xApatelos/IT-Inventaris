# Operational workflows reference

This page is the operator-facing summary of the rules the application
enforces. The authoritative implementation notes live in ADR 0007–0009
(and ADR 0015 for the bulk transfer).

## Bulk transfer (v2, ADR 0015)

`POST /api/assets/bulk-transfer` moves many assets to ONE target custodian
in a single transaction, guarded by an `Idempotency-Key`.

- Body: `{"asset_ids": [1..100 unique], "target_custodian_id", "reason"}`.
- Hard failures (unknown assets `unknown_assets`, inactive target
  `inactive_custodian`) reject the whole call before any write.
- Per asset the single-transfer rules apply; non-transferable assets are
  **skipped with a reason** (retired / under maintenance / no custodian /
  already at target) while everything else transfers with a history row and
  an `asset.transfer` audit event sharing the request id.
- Same selection + same key = replay (even in a different row order — the
  canonical payload sorts the ids). New key + same selection = a new
  operation that reports all-skips.
- UI: select rows in the asset list (page-scoped selection) →
  "Transfer selected…" → target + reason → the modal shows per-asset
  outcomes and refreshes the list.

## Status × condition

`status` (operational) and `condition` (physical) are independent fields:

- status: `available`, `in_use`, `under_maintenance`, `retired`
- condition: `good`, `fair`, `poor`, `unknown`

## Status transition matrix

| from \ to | available | in_use | under_maintenance | retired |
| --- | :-: | :-: | :-: | :-: |
| available | — | ✓ | ✓ | ✓ |
| in_use | ✓ | — | ✓ | ✓ |
| under_maintenance | ✓ | ✓ | — | ✓ |
| retired | ✗ | ✗ | ✗ | ✗ |

Rules:

1. Every transition requires a reason (workflow supplies it; it is stored in
   `asset_status_history` and surfaced in the asset detail page).
2. Transitions are only possible through workflow endpoints — generic asset
   PATCH cannot change status or custodian.
3. `retired` is final. Retired assets are read-only in the normal workflow
   and keep their complete history; their asset tag is never reused.
4. An asset that is `in_use` always has an active custodian (enforced by the
   assignment workflows and completion validation).

## Time definitions

- All timestamps (`created_at`, `updated_at`, `opened_at`, `completed_at`,
  `changed_at`, `occurred_at`) are UTC, serialized with an explicit `Z`.
- Calendar dates (purchase, warranty, maintenance due, follow-up) are
  date-only without a timezone.
- **Overdue** and **due-soon** definitions apply to the overview page
  (milestone 3): a due date is *overdue* when it is before today (UTC), and
  *due soon* when it falls within the next 14 days; warranty is *expiring
  soon* within 30 days. The MVP ships no notifications — follow-ups are
  lists inside the app only.

## Assignment workflows (atomic)

| Operation | Precondition | Asset effect | History written |
| --- | --- | --- | --- |
| assign | unassigned, not retired/under maintenance | custodian set, `→ in_use` | assignment row + status row + audit |
| transfer | has custodian, target differs & active | custodian swapped, status kept | assignment row + audit |
| return | has custodian, not retired/under maintenance | custodian cleared, `→ available` | assignment row + status row (if transition) + audit |

Blocked with `409 asset_under_maintenance` while a repair has taken the
device out of service.

## Maintenance workflow

```
[create] ──open──▶ [start] ──in_progress──▶ [complete] ──completed
    │                    │
    └────────────────────┴──▶ [cancel] ──cancelled
```

- One active (open/in_progress) record per asset — enforced in the service
  AND by the database partial unique index.
- `inspection` / `preventive` never change asset status. A `repair` with
  *requires downtime* moves the asset to `under_maintenance` and remembers
  the previous status.
- Completion requires: action taken, outcome, and — for downtime repairs —
  an explicit final status (`available` or `in_use`; `in_use` only with a
  valid custodian). Completion time is server-generated and can never be
  earlier than the opening time (service rule + CHECK constraint).
- Cancellation restores the recorded pre-downtime status explicitly.
- Cost: integer minor units + 3-letter currency, provided together; different
  currencies are never summed (the overview milestone will show per-currency
  totals).

## Transactions, audit, and idempotency

- Every workflow is one database transaction: asset change + history rows +
  audit events (+ idempotency key row). Any failure rolls back everything —
  there are no partial writes to clean up manually.
- Every workflow endpoint requires an `Idempotency-Key` header. Retrying the
  same key+payload replays the stored response (`Idempotency-Replayed:
  true`); the same key with a different payload is rejected. See ADR 0008.
- The audit trail helps trace workflows; it is not an anti-tamper log and,
  without authentication, the actor label is not a verified identity. See
  ADR 0009.
