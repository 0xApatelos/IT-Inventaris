# ADR 0005 — API conventions: envelopes, allowlists, no CORS, loopback

- Status: accepted (2026-11-27)

## Decision

1. **Error envelope.** Every non-2xx response is
   `{"error": {"code": string, "message": string, "details"?: object}}`.
   Field problems land in `details.field_errors: [{field, message}]` so forms
   can map them back to inputs. Stack traces never leave the server; logs
   sanitize payloads by logging only codes/classes.
2. **Pagination envelope.** `GET /api/assets` returns
   `{items, page, page_size, total, total_pages}`. Limits: `page_size ≤ 100`,
   `page ≥ 1`; out-of-range pages return an empty `items` with meta intact.
   Sorting uses a Literal allowlist (FastAPI validates) plus a stable
   `id ASC` tie-break, so pagination is deterministic.
3. **Search safety.** The `q` parameter is matched literally: `%` and `_` are
   escaped, queries are parameterized through SQLAlchemy (tested with
   wildcard-shaped serials).
4. **Unknown fields are rejected**, never ignored silently
   (`extra="forbid"` on all request schemas).
5. **No CORS.** The browser always calls same-origin `/api` (Vite proxy →
   127.0.0.1:8000). The backend binds to loopback; this combination makes a
   Host/Origin allowlist redundant for the MVP, which is documented rather
   than half-implemented. A LAN/public phase must add real access control
   first (ADR 0001).
6. **Timestamps** are stored as naive UTC and serialized with an explicit `Z`
   suffix; calendar dates (purchase, warranty, maintenance due) are date-only
   with no timezone.
7. **`GET /api/assets/facets`** exists to feed the category filter dropdown
   from real data; it is a small, bounded, purpose-built read endpoint, not a
   generic query surface.

## Consequences

- Error handling is uniform across backend tests and the frontend client
  (`ApiError`), so UI states (loading/empty/error/retry) can be tested
  behaviorally.
