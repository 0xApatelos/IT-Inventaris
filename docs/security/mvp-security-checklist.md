# MVP security checklist (verification within MVP limits)

Scope: **local single-operator application without authentication** (ADR 0001).
This checklist documents what was checked and how — it does NOT claim the app
is hardened for LAN/public exposure. That requires a separate security phase
(authentication, authorization, session/CSRF protection).

Checked: 2026-11-27 (updated for v2 slice 3), against the running build in
this repository.

| # | Check | Result | How it was verified |
|---|---|---|---|
| 1 | Backend binds to loopback only | **pass** | `ss -tlnp` shows uvicorn on `127.0.0.1:8000`; started with `--host 127.0.0.1` in all docs/scripts |
| 2 | Frontend has no absolute backend URLs | **pass** | `grep -rn "localhost:8000\|127.0.0.1:8000" frontend/src` → none; browser uses relative `/api` through the Vite proxy |
| 3 | No CORS enabled / no wildcard CORS | **pass** | response headers contain no `Access-Control-*` (verified via curl); `CORSMiddleware` is not mounted |
| 4 | No HTML injection surface (XSS) | **pass** | `grep -rn "dangerouslySetInnerHTML\|innerHTML\|eval("` over `backend/app` and `frontend/src` → none; React renders text nodes only; audit `before/after` JSON is stringified before rendering |
| 5 | No shell execution in application code | **pass** | `grep -rn "subprocess\|os.system\|popen" backend/app` → none (subprocess is used only by the E2E harness, which starts the app's own servers) |
| 6 | SQL injection | **pass** | all queries go through SQLAlchemy (parameterized); search input is LIKE-escaped and covered by tests with wildcard-shaped payloads |
| 7 | Server-side input validation | **pass** | Pydantic schemas with `extra="forbid"`, length caps, enum/date checks; unknown fields rejected 422 (tested) |
| 8 | No stack traces to clients | **pass** | unexpected errors → `500 {"error":{"code":"internal_error",…}}` (tested, including the mid-workflow crash test); logs record exception classes/codes, not payloads |
| 9 | Log injection / payload logging | **pass** | request bodies are never logged; uvicorn access logs contain path+status only; logged identifiers (codes, actor label, request id) are internal constants, whitespace-collapsed values, or UUID hex |
| 10 | No secrets in code, logs, or docs | **pass** | grep shows only the per-process preview-token secret machinery (`secrets.token_hex(32)`, never persisted or logged); `.env.example` holds no credentials |
| 11 | Preview tokens bound to content + server secret | **pass** | HMAC-SHA256 over the file hash with a random per-process secret; mismatch/tamper tested (`preview_token_invalid`) |
| 12 | Import size/row limits (resource abuse) | **pass** | 1 MB / 1000 rows enforced → `413`/`422` (tested) |
| 13 | Pagination/list caps (resource abuse) | **pass** | `page_size ≤ 100`, sorted allowlists, facet lists capped |
| 14 | CSV parsing safety | **pass** | stdlib `csv` module; formula-injection escape on export (unit-tested); no macro/formula interpretation server-side |
| 15 | Foreign keys & enum CHECK constraints on | **pass** | `PRAGMA foreign_keys=ON` per connection (tested at DB level) |
| 16 | No hard deletes | **pass** | no DELETE endpoints; history is append-only; retirement keeps everything (tested) |
| 17 | Demo/synthetic data only | **pass** | seed data is fictional and labeled; no real inventory or personal data anywhere |
| 18 | CSRF posture (honest limitation) | **partial, mitigated** | session cookie is SameSite=Lax (cross-site POST does not attach it); write endpoints require a JSON body + `Idempotency-Key` custom header, which a plain cross-site form cannot produce; the loopback bind is the primary control. CSRF tokens remain future work for any non-loopback deployment |
| 19 | Authentication / authorization | **implemented for writes (v2, ADR 0014)** | CLI-provisioned operator, scrypt-hashed passwords (salted, parameters encoded), HMAC-signed HttpOnly SameSite=Lax session cookie (12 h, per-process secret → restart signs out); one middleware enforces sign-in for POST/PATCH/PUT/DELETE under /api (bootstrap mode until the first operator exists); reads intentionally open — loopback remains the visibility boundary. No role separation, no login rate limiting, no server-side session revocation, no failed-login audit: recorded as next security candidates |
| 20 | HTTPS / transport security | **absent by scope** | loopback traffic only; a public deployment would need TLS termination — out of MVP scope |

## Residual risks (explicit)

- Anyone with local shell access (or access to the sandbox preview URL) can
  READ all data; writes require the operator password, but the sandbox
  preview is still a demo surface for synthetic data.
- Sessions do not survive a backend restart and there is no server-side
  revocation list — logout clears the cookie client-side.
- No login rate limiting / lockout; the operator password is the only
  secret, and it lives with the person running the app.
- `audit_events` is tamperable by direct DB access; signed-in attribution is
  real but the trail is not cryptographic.
- SQLite is single-writer; no protection against concurrent-writer contention
  beyond `busy_timeout`.
