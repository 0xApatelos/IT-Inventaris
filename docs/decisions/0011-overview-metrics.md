# ADR 0011 — Overview metrics and their definitions

- Status: accepted (2026-11-27)

## Context

The spec requires an operational overview computed from the database with
documented definitions, no decorative charts, and no invented numbers.

## Decision

`GET /api/overview` returns only numbers that come from a query:

| Metric | Definition |
|---|---|
| total_assets | COUNT of assets |
| by_status / by_condition | GROUP BY counts over the two enum fields |
| active_maintenance | COUNT of maintenance records with status `open` / `in_progress` |
| overdue maintenance | assets (EXCLUDING `retired`) whose `next_maintenance_due_on` < today (UTC); top 10 items by date |
| due soon | due date within the next 14 days including today (UTC) |
| warranty expiring soon | `warranty_expires_on` within the next 30 days including today (UTC); plus an `expired` count |
| maintenance costs | SUM of `cost_minor_units` of COMPLETED records that have a cost, GROUPED BY currency — different currencies are never summed |

- Follow-up lists are capped at 10 items each and link to the asset detail
  page; the counts are always the full count.
- Retired devices are excluded from follow-ups/warranty metrics on purpose:
  a retired device needs no maintenance follow-up. This is stated on the
  page itself.
- The same definitions are rendered verbatim on the Overview page and live in
  `docs/workflows/workflows.md` ("Time definitions"). The MVP ships no
  notifications — follow-ups exist only as lists in the app.
- No charts, no skill percentages, no invented aggregates. Currency totals
  are displayed per currency with the record count.
