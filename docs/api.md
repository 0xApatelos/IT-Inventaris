# API reference

Reference for the HTTP API served by the FastAPI backend. This page documents
the verified contract (checked against the running app and the test suite);
the machine-readable source of truth is the OpenAPI schema at
[`/api/openapi.json`](http://127.0.0.1:8000/api/openapi.json) — browsable via
FastAPI's generated UI at [`/api/docs`](http://127.0.0.1:8000/api/docs) —
while the app runs.

Design rationale lives in the ADRs: conventions & envelope (0005), workflows
(0007), idempotency (0008), CSV import/export (0010, 0013), auth (0014), bulk
transfer (0015).

## Conventions

- **Base URL (dev):** `http://127.0.0.1:8000` — or the Vite dev proxy on
  `http://127.0.0.1:5173/api` (same paths). The API is loopback-only by
  design; there is no CORS (ADR 0005).
- **Success responses** are flat JSON objects (no envelope). List endpoints
  return a page object: `{"items": [...], "page", "page_size", "total",
  "total_pages"}`.
- **Error responses** use one shape:
  `{"error": {"code", "message", "details?"}}` with a precise HTTP status.

## Authentication (ADR 0014)

- Session cookie `asset_session` (signed HMAC token, TTL
  `APP_SESSION_TTL_HOURS`, default 12). Operators are provisioned with the
  CLI (`python -m scripts.create_operator`), not through the API.
- **Every write method (POST/PATCH) on `/api/*` except `/api/auth/*` returns
  `401 unauthenticated` without a valid session.** Reads stay open.
- **Bootstrap mode:** while zero operators exist, writes are open (single-
  operator local tool) and audit events record a bootstrap actor. Creating
  the first operator flips the app to enforced mode.
- Only `/api/auth/login`, `/api/auth/logout`, `/api/auth/status` skip the
  middleware. Failed logins are not audited (anti-enumeration).

## Idempotency (ADR 0008)

Every state-changing **workflow** endpoint (assign / transfer / return /
retire / maintenance create-start-complete-cancel / **bulk-transfer** /
import commits) requires the `Idempotency-Key` header:

| Situation | Result |
|---|---|
| Missing / empty key | `422 idempotency_key_required` |
| Key longer than 200 chars | `422 idempotency_key_too_long` |
| Same key + same canonical payload | **Replay**: stored response verbatim + `Idempotency-Replayed: true`, no new writes |
| Same key + different payload | `422 idempotency_key_payload_mismatch` |

The canonical payload sorts `asset_ids` for the bulk endpoint, so submitting
the same selection in a different row order is still a replay.

## Error codes you will actually see

| Status | Code | Meaning |
|---|---|---|
| 400 | (import) invalid CSV | Malformed file / oversized (see CSV guide) |
| 401 | `unauthenticated` | Write without a session (enforced mode) |
| 401 | `invalid_credentials` | Login with wrong username/password |
| 404 | — | Unknown id |
| 409 | `version_conflict` | PATCH with a stale `version` (details include the current record) |
| 409 | `username_taken` | Operator username already exists |
| 422 | `validation_error` | Field-level problems (`details.field_errors[]`) |
| 422 | workflow codes | e.g. `unknown_assets` (with `missing_asset_ids`), `inactive_custodian`, `already_retired`, frozen/under-maintenance violations |
| 422 | `idempotency_key_required` / `_too_long` / `_payload_mismatch` | Idempotency contract violations |

## Endpoints

Auth column: 🔓 public read · 🔐 session required · 🔑 `Idempotency-Key` required.
(All POST/PATCH need a session in enforced mode — 🔐 is implied everywhere.)

### System

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/health` | 🔓 | Liveness probe |
| GET | `/api/overview` | 🔓 | DB-computed dashboard metrics (ADR 0011) |

### Assets

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/assets` | 🔓 | Filters: `q, status, condition, category, location_id, custodian_id`; `sort, order, page, page_size` |
| POST | `/api/assets` | 🔐 | Create; tag format validated (ADR 0003) |
| GET | `/api/assets/facets` | 🔓 | Distinct categories for filter dropdowns |
| GET | `/api/assets/{id}` | 🔓 | Full record incl. location/custodian refs |
| PATCH | `/api/assets/{id}` | 🔐 | Requires `version` (optimistic concurrency, ADR 0004) |
| GET | `/api/assets/{id}/history` | 🔓 | `{assignments, status_history, maintenance, audit}` |

### Workflows (single asset)

Payloads: assign/transfer `{custodian_id, reason}`, return/retire `{reason}`;
maintenance create `{summary, reported_issue?, follow_up_due_on?, cost_minor_units?, currency?, notes?}`,
complete `{action_taken, outcome, diagnosis?, follow_up_due_on?, cost_minor_units?, currency?, notes?}`,
cancel `{reason}`. Every call writes history + audit rows in one transaction
(ADR 0007/0009).

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/api/assets/{id}/assign` | 🔐 🔑 | From `available`/`in_use` (with another custodian) |
| POST | `/api/assets/{id}/transfer` | 🔐 🔑 | Custodian → custodian, status unchanged |
| POST | `/api/assets/{id}/return` | 🔐 🔑 | Back to `available`, custodian cleared |
| POST | `/api/assets/{id}/retire` | 🔐 🔑 | Terminal status; read-only afterwards |
| POST | `/api/assets/{id}/maintenance` | 🔐 🔑 | Creates the maintenance record |
| POST | `/api/maintenance/{id}/start` | 🔐 🔑 | Freezes assignment ops while under maintenance |
| POST | `/api/maintenance/{id}/complete` | 🔐 🔑 | Restores the pre-maintenance status |
| POST | `/api/maintenance/{id}/cancel` | 🔐 🔑 | Aborts the record |

### Bulk transfer (ADR 0015)

| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | `/api/assets/bulk-transfer` | 🔐 🔑 | `{asset_ids: 1..100 unique, target_custodian_id, reason}` → counts + per-asset `transferred[]`/`skipped[]`; hard failures (`unknown_assets`, inactive target) reject before any write |

### Locations & custodians

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET / POST | `/api/locations` | 🔓 / 🔐 | Create needs a session |
| PATCH | `/api/locations/{id}` | 🔐 | Rename/description |
| GET / POST | `/api/custodians` | 🔓 / 🔐 | Includes `active` flag |
| PATCH | `/api/custodians/{id}` | 🔐 | Deactivate instead of delete (referenced by history) |

### Maintenance queries

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/maintenance` | 🔓 | Filters: `status, type, q, sort, order, page, page_size` |
| GET | `/api/maintenance/counts` | 🔓 | Queue counters for the nav badge |
| GET | `/api/maintenance/{id}` | 🔓 | One record |

### CSV import / export (ADR 0010, 0013)

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/imports/assets/template` | 🔓 | CSV template with allowed columns |
| POST | `/api/imports/assets/preview` | 🔐 | Raw CSV body → per-row validation, **no writes** |
| POST | `/api/imports/assets/commit` | 🔐 🔑 | Raw CSV + `X-Preview-Token` header → all-or-nothing insert |
| POST | `/api/imports/assets/updates/preview` | 🔐 | Update mode: match by `asset_tag`, diff preview |
| POST | `/api/imports/assets/updates/commit` | 🔐 🔑 | Same token+key contract; update-scoped token |
| GET | `/api/exports/assets.csv` | 🔓 | Follows the asset list filters; BOM + formula-injection guard |

Workflow fields (status, custodian, condition, history) are **rejected** in
import files — those changes go through workflows only.

### Audit & auth

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/audit` | 🔓 | Filters: `entity_type, entity_id, action`; `page, page_size`; newest first |
| POST | `/api/auth/login` | 🔓 | `{username, password}` → sets the session cookie |
| POST | `/api/auth/logout` | 🔓 | Clears the session |
| GET | `/api/auth/status` | 🔓 | `{mode, authenticated, username, display_name}` |

## Example session

```bash
BASE=http://127.0.0.1:8000

# Login (enforced mode) — stores the cookie
curl -c cookies.txt -X POST "$BASE/api/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"username":"demo","password":"demo-pass-123"}'

# One audited transfer (retry-safe: reuse the same key on network failure)
curl -b cookies.txt -X POST "$BASE/api/assets/3/transfer" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 0b6c2e5a-transfer-3-to-2" \
  -d '{"custodian_id": 2, "reason": "desk move"}'

# Replay — stored response, Idempotency-Replayed: true, no second write
curl -b cookies.txt -i -X POST "$BASE/api/assets/3/transfer" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 0b6c2e5a-transfer-3-to-2" \
  -d '{"custodian_id": 2, "reason": "desk move"}'

# Bulk move six devices in one audited batch
curl -b cookies.txt -X POST "$BASE/api/assets/bulk-transfer" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: offboarding-2026-11-27" \
  -d '{"asset_ids":[3,4,5,6,7,8],"target_custodian_id":2,"reason":"offboarding handover"}'
```

## Honest limits

- Loopback + single operator only; put a TLS-terminating proxy in front
  before exposing it anywhere (see the security checklist).
- No pagination cursor, no rate limiting on login (roadmap), no multi-user
  roles (deferred on purpose — ADR 0015).
- The audit trail is application-level; it is not a tamper-proof ledger.
