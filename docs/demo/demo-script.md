# Demo script for interviews (5–10 minutes)

All data shown is synthetic. The app is a local single-operator MVP without
authentication — say this openly when presenting; it lands better than
discovering it in questions.

Preparation (once, before the interview):

```bash
# Terminal 1 — backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
python3 -m pip install -e ".[dev]"
python3 -m alembic upgrade head
python3 scripts/seed_demo.py
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — frontend
cd frontend && npm install && npm run dev
```

Optional reset to a clean demo: stop the backend, delete `backend/data/app.db`
(after confirming you do not need it), then `alembic upgrade head` +
`scripts/seed_demo.py` again. To demo authentication (v2), create an operator
first — `python scripts/create_operator.py --username demo` — and mention
honestly: "single operator account; writes require sign-in, reads stay open,
the loopback bind is still the main boundary."

---

## 0. Frame the problem (30 seconds)

> "Device data lived in spreadsheets: nobody could answer where a device is,
> who is responsible, what its repair history is, or what needs follow-up.
> This is a small, honest internal tool that answers exactly those six
> questions — no chatbot, no enterprise platform."

## 1. Overview (1 minute) — `docs/evidence/demo-01-overview.png`

- Every number is computed from the database; definitions are printed on the
  page itself (overdue < today UTC, due soon ≤ 14 days, warranty ≤ 30 days).
- Costs are per currency — point out IDR is never summed with USD.

## 2. Asset list & detail (2 minutes) — demo-02 / demo-03

- List: search + filters + sorting + pagination all live in the URL (refresh
  keeps the view — good talking point for shareable views).
- Detail: identification, responsibility, schedule — and the four history
  tabs (assignments / status / maintenance / audit).
- Point at the audit tab and say: "application-level trail, not anti-tamper;
  actor label is a display label because there is no authentication yet."
- Then open the **Audit** page (`/audit`): the same events across ALL
  entities, filterable by entity type and action, newest first. Good line:
  "every workflow step wrote its audit row in the same transaction as the
  change — this page is that ledger."

## 3. One full workflow (3 minutes) — the core story

1. Pick an available asset → **Assign** → choose a custodian → give a reason.
2. Asset turns **In use**; status history shows `available → in_use`.
3. **Log a maintenance record** → type Repair → tick *Requires downtime* →
   asset turns **Under maintenance**; note that assignment actions are frozen
   now (try clicking Assign — it is disabled and the API would 409 anyway).
4. **Start work** → **Complete…** → fill action + outcome + final status
   "In use" → asset returns to **In use**; history shows
   `in_use → under_maintenance → in_use`; the audit trail has one row per
   step with the request id.

While it runs, mention: every step is one database transaction — asset change,
history rows, and audit rows commit together or not at all; retries are safe
because every workflow call carries an idempotency key.

Bulk version (v2): in the asset list, tick two rows → "Transfer selected…" →
target + reason → one audited batch moves both, with per-asset skip reasons
for anything not transferable. Good line: "offboarding six devices is one
operation, fully audited, retry-safe."

## 4. CSV import preview (1–2 minutes) — demo-05

- Download the template (or use `sample-data/assets-sample.csv`).
- Preview: valid/invalid rows with row numbers; unknown locations/custodians
  flagged **(new)**; commit disabled while any row is invalid — all-or-nothing.
- Commit (optional): assets appear immediately; a retry of the same commit is
  a no-op (idempotent). State clearly: import only creates NEW assets, it
  never changes existing ones.

## 5. Authentication & audit (v2, 1 minute)

- If an operator exists: point at the header chip + Sign out, then show that
  a signed-out write attempt redirects to `/login`.
- Line to say: "every audited change now carries a signed-in identity — the
  audit page shows who did what, when, and with which request id."
- Be explicit about the boundary: reads are open and the backend binds to
  loopback only; a public deployment needs TLS, role separation, rate
  limiting, and session revocation (recorded in the roadmap).

## 6. Tests & honesty (1 minute)

- ~200 behavioral tests: backend (pytest, throwaway DBs, real migrations) and
  frontend (Vitest), plus Playwright E2E lifecycle runs (with screenshots
  committed under `docs/evidence/`), including a signed-in flow.
- Trade-offs to name proactively: SQLite single-writer; no auth by scope;
  audit not anti-tamper; no notifications — follow-ups are lists in the app.

## Likely questions & honest answers

- **"Is it production-ready?"** — No. It is a local MVP; the security
  checklist in `docs/security/` states what was checked and what is absent.
- **"Why not PostgreSQL?"** — Single operator, zero-ops setup; the data model
  uses portable SQLAlchemy types, so migrating later is a config change, not
  a rewrite.
- **"Why is 'available with custodian' allowed?"** — A spare laptop still has
  a responsible person; documented in ADR 0006 and handled by the return
  workflow.
- **"What about updates of imported assets?"** — Import is create-only by
  design (v2 roadmap); edits go through the audited PATCH flow.
- **"How do you know the workflows are correct?"** — The transition matrix and
  every guard have tests; the E2E proves one full lifecycle against a real
  browser and real servers.
