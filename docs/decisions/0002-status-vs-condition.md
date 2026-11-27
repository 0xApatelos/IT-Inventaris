# ADR 0002 — Status and condition are separate; workflows own status

- Status: accepted (2026-11-27)

## Context

Spreadsheets commonly mix "the device is broken" with "the device is
retired/being repaired". This corrupts both inventory counts and follow-up.

## Decision

- `condition` ∈ {good, fair, poor, unknown} describes the physical state.
- `status` ∈ {available, in_use, under_maintenance, retired} describes the
  operational state, governed by a transition matrix (enforced from milestone
  2).
- Generic asset CRUD cannot change `status` or `custodian_id`; those fields
  are excluded from the PATCH schema (extra fields are rejected with 422) and
  will only change via workflow endpoints (assign/transfer/return/retire,
  maintenance start/complete/cancel).
- Every newly created asset starts as `available`. There is no API path that
  creates an asset directly as `in_use` or `retired` (imports likewise,
  per the milestone-3 import policy).
- Retired assets are read-only in normal workflows: the service rejects
  PATCH with `409 asset_retired_readonly` (tested).

## Consequences

- Until milestone 2 ships, seeded/UI-created assets stay `available`; demo
  status variety will be produced through real workflow operations, not by
  direct database writes.
- The UI displays status/condition badges with text labels (never color-only).
