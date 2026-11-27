# ADR 0004 — Optimistic concurrency with a version column

- Status: accepted (2026-11-27)

## Context

Even single-operator tools get stale-browser problems: two tabs, a forgotten
window, or (later) an import racing an edit. Silently last-write-wins would
corrupt data.

## Decision

- `assets.version` (integer, starts at 1) is the optimistic-concurrency token.
- Clients must send the `version` they read in PATCH. The update is performed
  as a single atomic statement:
  `UPDATE assets SET ... , version = version + 1 WHERE id = ? AND version = ?`
  inside a transaction, protected by SQLite's single-writer lock. `rowcount`
  decides success — there is no separate "read then compare" race.
- Zero affected rows → `409 version_conflict` whose `details` include
  `current_version` and the full current asset, so the UI can show what
  changed.
- The UI never discloses the draft silently: on conflict it offers
  "Discard my draft and reload latest" and "Keep my draft and save over the
  latest version" (the second is an explicit overwrite decision, documented
  in the button label).
- Absent fields in PATCH mean "unchanged"; explicit `null` clears optional
  fields; empty strings normalize to clear for optional text.

## Consequences

- No-op PATCHes (no changed fields) return the current state without bumping
  the version.
- Idempotency keys for workflow endpoints arrive in milestone 2; version
  checking already prevents silent loss on ordinary edits.
