# 0013 — CSV import that updates existing assets

Date: 2026-11-27
Status: accepted
Scope: v2 slice 2 (follows the global audit page, ADR 0012)

## Context

The create import (ADR 0010) rejects tags that already exist. Real inventory
work needs bulk edits too (model renames, condition refreshes, notes), but
re-uploading everything through the PATCH API is not realistic for hundreds
of devices. The v2 roadmap listed "import that can update existing assets"
as the second slice.

The hard constraint is the workflow model: status and custodian changes are
workflow actions with their own histories (ADR 0007), and "import never
carries workflow state" was a stated rule since milestone 3.

## Decision

1. **Separate endpoints, same template:** `POST /api/imports/assets/updates/
   preview` and `POST /api/imports/assets/updates/commit`. The create import
   keeps its semantics untouched (existing tag = error there); update mode
   inverts it (missing tag = error). One template serves both; rows state
   only the columns they want to change.
2. **Match key:** `asset_tag` (normalized). Tags stay immutable.
3. **Empty cell = leave unchanged.** There is no clearing via CSV — clearing
   a field is a deliberate single-asset decision, done in the edit form. This
   removes the whole "explicit empty vs forgotten column" ambiguity.
4. **Workflow fields are rejected, not ignored** (mirrors `AssetUpdate`):
   - `custodian` naming a different active custodian → row error
     `custodian_change_not_allowed` (message: use assign/transfer);
   - the custodian cell naming the CURRENT custodian is fine (no-op field);
   - there is still no `status` column (header validation rejects it);
   - retired assets are read-only.
5. **No reference-data creation in update mode:** an unknown location name or
   custodian name is a row error. Bulk edits must not silently grow the
   reference tables (create mode keeps auto-creation — that is initialization,
   not mutation).
6. **Preview shows a real diff** per row against the CURRENT asset state
   (`{field, from, to}`; `null` renders as "empty"), plus an action of
   `update` or `none`. Rows with zero diffs are valid, get a warning, and are
   skipped at commit (no version bump, no audit row).
7. **Commit recomputes the diff at commit time.** The CSV carries no
   `version` column, so there is no optimistic-locking check; instead the
   commit re-parses and re-validates against the current database inside the
   idempotent transaction — last-writer-wins at commit, fully audited
   (before/after show the real transition). Honest limitation, acceptable for
   a single-operator MVP; a version column would make the format brittle for
   spreadsheet users.
8. **Each actually-updated asset** gets `version+1`, `updated_at`, and one
   `asset.updated` audit row whose `after` carries `source: csv_import` and
   the file hash prefix — same action as UI edits, distinguishable origin,
   no new audit action (keeps the ADR 0012 contract stable).
9. **Tokens are scope-bound:** the preview token signs `mode + file_sha256`.
   A create-preview token cannot authorize an update-commit for the same
   bytes (`409 preview_token_invalid`). Idempotency keys are endpoint-scoped
   since ADR 0008, so no cross-mode key collision either.
10. **All-or-nothing unchanged:** one invalid row rejects the whole file;
    mid-transaction constraint failures roll everything back
    (`409 import_conflict`).

## Consequences

- Bulk reassignment remains future work — it belongs to a workflow-layer
  bulk action (with its own history semantics), not to CSV field mapping.
- The update summary adds `update_count` / `no_change_count`; the UI shows a
  segmented mode toggle on the import page and renders the diff rows.
- New per-row error texts (not new codes): unknown tag, unknown location,
  unknown custodian, custodian change, retired asset, serial owned by another
  asset, warranty vs effective purchase date.
- Evidence: `docs/evidence/e2e-06..08-import-update-*.png` (Playwright run
  against dedicated servers + throwaway DB).
