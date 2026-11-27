# 0014 — Operator authentication (writes require sign-in)

Date: 2026-11-27
Status: accepted
Scope: v2 slice 3 — the "authentication as a separate security phase" item
from the v2 roadmap. Revises parts of ADR 0001 (no-auth scope) and ADR 0009
(actor is a display label).

## Context

Until now the app had no authentication at all: audit `actor_label` values
were display labels, and any local process could write. The MVP boundary was
the loopback bind alone. The v2 roadmap reserved authentication as its own
slice — not sprinkled onto other work — because it changes the security
posture of every endpoint.

## Decision

1. **One operator role, CLI provisioning.** New `operators` table (migration
   0003: username unique lowercase, display name, scrypt password hash).
   Accounts are created/reset with `backend/scripts/create_operator.py`
   (password via prompt or `--password-stdin`; never argv). There is no web
   registration — a local tool does not need one, and the CLI keeps the
   bootstrap story explicit.
2. **Bootstrap vs enforced mode.** With ZERO operators, writes stay open and
   the audit actor falls back to the configured display label (previous
   behavior) — a fresh install is not locked out. Once the first operator
   exists, WRITE methods (POST/PATCH/PUT/DELETE) under `/api` require a
   valid session (`401 unauthenticated`), enforced in one middleware.
   **Reads stay open by design**: data visibility remains bounded by the
   loopback bind, stated on the login page and in the security checklist.
3. **Sessions are HMAC-signed cookies** (`asset_session`, payload
   `{sub, exp}`, base64url + HMAC-SHA256 with a per-process secret):
   HttpOnly, SameSite=Lax, Path=/, 12 h TTL (`APP_SESSION_TTL_HOURS`).
   - No `Secure` flag: the app runs on plain loopback HTTP; TLS must come
     first for any public exposure.
   - No server-side session store: restart invalidates all sessions (same
     trade-off as import preview tokens, ADR 0010). Logout clears the cookie
     client-side; there is no server-side revocation list.
   - Passwords: `hashlib.scrypt` (stdlib, no new dependency), salted,
     parameters encoded in the stored string.
4. **Attribution.** The middleware places the verified username in
   `request.state.actor_label`; `deps.get_actor_label` prefers it. Every
   audit row and assignment history row written while signed in now carries
   a REAL identity. Successful logins are audited (`auth.login`, entity
   `operator`); operator creation/resets from the CLI are audited
   (`operator.created` / `operator.password_reset`, actor `cli`). Failed
   logins are not audited (no user enumeration; server log only).
5. **Enforcement placement**: one FastAPI middleware checks
   method + path prefix; `/api/auth/*` is always reachable (login must work;
   logout always succeeds). This keeps every other endpoint untouched.
6. **Frontend**: `AuthProvider` fetches `/api/auth/status`; the header shows
   the signed-in operator + Sign out (Sign in link only in enforced mode);
   the client dispatches `auth:unauthenticated` on 401 `unauthenticated`
   and the shell redirects to `/login` remembering the origin. The login
   page explains bootstrap mode honestly.

## Consequences

- The "no authentication" limitation is closed for WRITES; the README,
  footer, and security checklist were updated to the new posture.
- Login sessions die on backend restart — run the preview again / log in
  again (single documented recovery path).
- Multi-operator role separation, rate limiting on login, server-side session
  revocation, and audit of failed logins are explicitly NOT in this slice;
  they are recorded as the next security-phase candidates.
- The import/update/commit endpoints are covered by the same middleware —
  a signed-in operator is required to commit imports in enforced mode.
- Tests: the whole pre-existing suite passes untouched (bootstrap mode);
  new tests pin enforced-mode behavior, token tampering/expiry, scrypt
  format, attribution, and the CLI. E2E provisions an operator via the real
  CLI and both flows sign in through the UI.
