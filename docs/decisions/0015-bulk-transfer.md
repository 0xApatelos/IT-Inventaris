# 0015 — Bulk transfer workflow (one audited batch)

Date: 2026-11-27
Status: accepted
Scope: v2 slice 4. Re-ordering note: role separation (the previously "next"
candidate) is deferred — for a single-operator local tool, admin/operator
roles are ceremony without value; bulk reassignment delivers real IT-ops
value and pairs with the CSV update slice (0013).

## Context

An offboarding (or a desk move) moves several devices from one person to
another. Until now that meant repeating the transfer workflow per asset —
correct but tedious for six laptops, and each repetition invites typos in
the reason field. The workflow layer already had everything needed: transfer
semantics, assignment history, audit events, optimistic guards, idempotency.

## Decision

1. **One endpoint:** `POST /api/assets/bulk-transfer` with
   `{asset_ids[1..100] unique, target_custodian_id, reason(1..500)}` +
   `Idempotency-Key`. The selection is EXPLICIT (the operator ticks rows in
   the UI) — not "everything custodian X has"; a blanket move is too easy to
   get wrong and hard to review.
2. **Hard failures reject before any write (all-or-nothing):** unknown asset
   ids → `422 unknown_assets` (with the missing ids), inactive/unknown
   target → `422`. One failed call changes nothing.
3. **Soft skips, not errors:** each asset that cannot transfer is SKIPPED
   with an explicit reason that mirrors the single-transfer preconditions
   exactly — retired, under maintenance, no custodian, already at the
   target. Bulk reality is mixed selections; skips keep one batch call
   useful without pretending partial success is failure.
4. **One transaction:** every transferred asset gets its assignment-history
   row and an `asset.transfer` audit event, all sharing the request id (and,
   since ADR 0014, the signed-in operator identity). NO new audit action —
   the ADR 0012 contract stays untouched; the shared request id is the batch
   marker, and the response body carries the summary.
5. **Idempotency:** the canonical payload sorts `asset_ids`, so submitting
   the same selection in a different row order is a REPLAY
   (`Idempotency-Replayed: true`), not a second execution. A new key with
   the same selection is a NEW operation — and then every asset is already
   at the target, so it reports all-skips (safe by construction).
6. **No version bump:** consistent with the single transfer — `version`
   guards PATCH conflicts; workflow moves are history-tracked operations.
7. **UI:** the asset list gains a page-scoped checkbox column and a bulk
   bar; changing filters/page clears the selection (a batch must be
   reviewed from the rows actually visible). The modal shows the exact
   per-asset outcome (transferred / skipped with reason) after commit and
   refreshes the list.

## Consequences

- The audit page shows N `asset.transfer` rows for a batch, grouped by the
  request id — acceptable and honest; a dedicated "bulk operation" summary
  row would add a contract change for little value.
- Bulk ASSIGN (available → custodian) and bulk RETURN are deliberately not
  included; they can follow the same pattern if real usage asks for them.
- Response shape: `{requested/transferred/skipped counts, transferred[],
  skipped[], target_custodian_id, reason}`.
- Evidence: `docs/evidence/e2e-09-bulk-transfer-dialog.png`,
  `e2e-10-bulk-transfer-result.png`.
