# ADR 0003 — Asset tag rules, serial numbers, and no hard deletes

- Status: accepted (2026-11-27)

## Context

Asset tags must be reliable join keys across history, exports, and imports.
Human-entered tags vary in case and spacing.

## Decision

1. **Normalization before uniqueness:** tags are trimmed, internal whitespace
   runs collapsed, and uppercased (`" it-lt-001 "` → `IT-LT-001`). The unique
   check and the stored value both use the normalized form.
2. **Tag charset:** `^[A-Z0-9][A-Z0-9 ._/-]{0,63}$` after normalization.
   Anything else is rejected with a field error.
3. **Tags are immutable after creation** (excluded from PATCH; the edit form
   shows them read-only). Rationale: history, labels, and future imports
   reference tags; re-tagging mid-life breaks traceability. Retired assets
   keep their tag — tags are never reused.
4. **Serial numbers:** blank/whitespace serials become NULL; duplicates are
   allowed (serials are manufacturer-scoped in reality) and this is
   documented as a rule, with a warning planned for the import preview.
5. **No hard deletes anywhere in the MVP.** Assets, locations, and custodians
   have no DELETE endpoints. Retired assets keep all history (history tables
   arrive in milestone 2; the read-only guard is already active).

## Consequences

- Uniqueness is enforced by a DB `UNIQUE` constraint as the final authority;
  the service pre-checks first to return a friendly `409 asset_tag_exists`.
- The UI normalizes tags client-side for preview parity, but the server
  remains the authority.
