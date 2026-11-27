# ADR 0009 — Audit log: scope, limits, and honest framing

- Status: accepted (2026-11-27)

## Decision

- `audit_events` records one row per business action: asset created/updated,
  assign/transfer/return/retire, maintenance created/started/completed/
  cancelled, custodian and location created/updated. Status changes caused by
  maintenance appear additionally as `asset.status_changed` events so the
  asset's trail is self-contained.
- `before`/`after` hold ONLY the relevant fields (JSON-encoded), never full
  row dumps or request payloads; e.g. `asset.created.after` lists the
  registration fields, `asset.updated` lists the changed fields with their
  old values. Notes-like free text is deliberately excluded from create
  snapshots.
- `actor_label` comes from `APP_OPERATOR_LABEL` (default `local-operator`).
- `request_id` is a per-request UUID from the HTTP middleware, returned to
  clients as the `X-Request-ID` response header and stored on every audit
  row, so a support question about "what happened at 14:32" can be answered
  with one correlation id.
- Audit rows are written in the SAME transaction as the business change — a
  rollback of the operation also rolls back its audit trail (tested by
  crashing mid-workflow: no partial history, no partial audit).

## What this audit log is NOT

- **Not anti-tamper**: anyone with direct access to the SQLite file can read
  and modify `audit_events`. It helps trace workflows; it does not resist a
  determined local operator.
- **Not non-repudiation**: without authentication, `actor_label` is a
  display label — it is documentation, not a verified identity.
- These limits are stated in the UI (asset detail audit tab) and in the
  README so nobody mistakes the trail for a security control.
