# ADR 0001 — MVP scope, tech stack, and owner decisions

- Status: accepted (2026-11-27)
- Owner: Raka Rendra Fayanto

## Context

The project must prove inventory/maintenance process understanding, data
modeling, business rules, and operational documentation — not enterprise
scale. The environment (sandboxed Debian, Python 3.13, Node 20) supports the
default stack.

## Decisions

1. **Stack:** FastAPI + SQLAlchemy 2.x + Alembic + Pydantic v2 + SQLite
   (backend); React + TypeScript + Vite + Tailwind (frontend); pytest and
   Vitest + Testing Library. No additional frameworks (no state library, no
   component kit) because the MVP's needs are small.
2. **Single-operator, no authentication.** The backend binds to loopback. A
   separate security phase would be required before any LAN/public exposure.
3. **Owner decisions recorded on 2026-11-27:**
   - CSV import reference policy: rows may reference unknown
     Locations/Custodians; the server will auto-create them, explicitly
     flagged ("NEW") in the import preview, with an all-or-nothing commit.
   - No git repository is initialized for now; the project lives as workspace
     files. No commits/pushes happen without explicit owner approval.
   - Demo cost data uses mixed IDR + USD on purpose, to exercise the
     "never sum different currencies" rule once maintenance costs exist
     (milestone 2/3).
4. **Phased delivery.** Milestone 1 (this one) is the inventory vertical
   slice: assets CRUD + list/detail/forms + locations/custodians + tests.
   Workflows, CSV, overview, E2E, and CI are later milestones and are labeled
   "planned" everywhere.

## Trade-offs

- SQLite (not Postgres) keeps setup trivial and is honest about single-writer
  limits; the model uses only portable SQLAlchemy types.
- No Redis/queue/auth infrastructure: nothing here needs them yet.
- The list endpoint exposes facets + filters designed for the milestone-3
  import/export reuse instead of ad-hoc endpoints.
