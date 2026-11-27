# ADR 0006 — Custodian rules and the "available with custodian" case

- Status: accepted (2026-11-27)

## Context

A custodian is the person responsible for a device — not a login account. The
spec requires: assets `in_use` must have an active custodian; inactive
custodians cannot receive assignments; a custodian holding assets cannot be
deactivated before their assignments are handled.

## Decision

1. **"Holding" definition.** A custodian holds an asset when any asset
   references them with status `available`, `in_use`, or `under_maintenance`.
   Rationale: a spare laptop still has a responsible person. Retired assets
   keep their custodian reference for history but no longer block
   deactivation.
2. **Deactivation rule (implemented in milestone 1):** PATCH setting
   `active=false` is rejected with `409 custodian_has_active_assets` and a
   count, while the custodian still holds assets (tested).
3. **Creation with custodian.** `POST /api/assets` accepts `custodian_id`
   (must reference an active custodian) — this models "register a device that
   already has an owner". Changing the custodian afterwards is reserved for
   the milestone-2 assignment workflow (assign/transfer/return), which will
   write AssignmentHistory atomically.
4. **Custodian display names are not unique** (two people may share a name);
   locations are unique case-insensitively (SQLite `COLLATE NOCASE`), tested.
5. **Minimum personal data:** display name and optional department only. No
   identity numbers, no contact details.

## Consequences

- In milestone 1, a custodian set at creation cannot yet be changed from the
  UI; the API guard and the UI copy both state this openly.
- When the assignment workflow lands, it must also handle "asset moves to
  retired while custodian set" by keeping the historical reference.
