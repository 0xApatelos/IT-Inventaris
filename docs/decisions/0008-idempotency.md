# ADR 0008 — Idempotency keys for workflow operations

- Status: accepted (2026-11-27)

## Context

Network retries (browser timeout, flaky proxy, user double-click) must not
create a second assignment, a second maintenance record, or duplicate audit
events. This matters even more once CSV import commit arrives.

## Decision

- All mutating workflow endpoints (assign/transfer/return/retire, maintenance
  create/start/complete/cancel — and, later, import commit) REQUIRE an
  `Idempotency-Key` header (missing → `422 idempotency_key_required`, max
  200 chars).
- The key is scoped to (key, endpoint) — enforced by a unique constraint.
- First execution: the operation and the stored response
  (`idempotency_keys.response_body`) are committed in ONE transaction.
- Retry with same key + endpoint + payload hash → the stored response is
  replayed verbatim with header `Idempotency-Replayed: true`; no business
  rows are written.
- Same key + endpoint with a DIFFERENT payload hash →
  `409 idempotency_key_payload_mismatch`.
- A FAILED operation rolls back everything including the key row, so the same
  key can be reused for the corrected attempt (tested).
- The payload hash is SHA-256 over a canonical JSON dump (sorted keys), so
  key ordering or formatting differences cannot bypass the mismatch check.

## Client behavior

- The UI generates a fresh key per submission attempt (`crypto.randomUUID`)
  and reuses it only when retrying the SAME payload (network errors). Field
  edits produce a new attempt and therefore a new key. This is why a 422 from
  validation followed by a corrected resubmission does not collide: failed
  attempts never stored a key row.

## Limits

- Replay is replay-only: it never re-executes. Side effects that happened
  after the original response (none exist in this app) are not redelivered.
- Keys are never logged in full (they are client data); only the outcome.
- Concurrency: SQLite serializes writers; a same-key race that slips past the
  pre-check is caught by the unique constraint and resolved by re-reading
  (replay or mismatch). The race path is defensive; the sequential behavior
  is what tests cover.
