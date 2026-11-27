# Setup & operations guide

Audience: anyone running this project from a clean checkout on Linux/macOS
(Windows works with minor shell adjustments). The MVP is a **local
single-operator application** — do not expose it to networks.

## Versions used and verified

| Component | Version verified in the build environment |
|---|---|
| Python | 3.13.18 |
| pip | 26.2.2 |
| FastAPI | 0.165.0 |
| Starlette | 1.10.0 |
| SQLAlchemy | 2.0.58 |
| Alembic | 1.20.1 |
| Pydantic | 2.14.4 |
| uvicorn | 0.54.0 |
| pytest | 8.4.2 |
| ruff | 0.17.6 |
| Node.js | 20.20.2 |
| npm | 10.8.2 |
| Vite | 7.3.8 |
| React / react-router-dom | 19.x / 7.x |
| Tailwind CSS | 4.x |
| TypeScript | 5.x |
| Vitest | 3.2.7 |

The `pyproject.toml` / `package.json` ranges accept compatible minors; the
table documents what was actually verified.

## 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e ".[dev]"
```

### Database & migrations

```bash
python3 -m alembic upgrade head
```

- Creates `backend/data/app.db` (path configurable via `APP_DB_PATH`, see
  `.env.example`).
- The app refuses to start against an unmigrated database with an explicit
  error telling you to run the command above.
- Migration state lives in `alembic_version`; re-running `upgrade head` is a
  no-op.

### Demo seed (explicit, idempotent)

```bash
python3 scripts/seed_demo.py            # default path
python3 scripts/seed_demo.py /tmp/x.db  # explicit path
```

- Seeds 4 locations, 5 custodians, 14 assets — **all fictional**.
- Re-runnable: existing rows are skipped, never updated or deleted.
- The seed never touches a database that already contains non-seed assets
  except by skipping what exists.

### Run the API

```bash
python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- OpenAPI docs: http://127.0.0.1:8000/api/docs
- The server binds to loopback. Binding to `0.0.0.0` or port-forwarding would
  expose unauthenticated read/write access to all data — not supported in the
  MVP.

## 2. Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 — proxies /api to 127.0.0.1:8000
```

Production build (typecheck + build):

```bash
npm run build
```

## 3. Operator account (authentication, ADR 0014)

The app starts in **bootstrap mode**: reads and writes are open and the audit
actor is the generic `local-operator` label. Create the first operator to
switch it to **enforced mode**, where WRITE endpoints require sign-in
(reads stay open; the loopback bind stays the visibility boundary):

```bash
cd backend
python3 scripts/create_operator.py --username raka --display-name "Raka R. Fayanto"
# prompts for the password (min 8 chars) — or non-interactive:
printf 'your-password\n' | python3 scripts/create_operator.py --username raka --password-stdin

# reset a forgotten password:
printf 'new-password\n' | python3 scripts/create_operator.py --username raka --reset --password-stdin
```

Notes:

- passwords are hashed (scrypt, salted) and never stored or logged in
  plaintext; passwords are never accepted as command-line arguments (visible
  in process listings);
- each successful login is audited (`auth.login`); CLI actions are audited
  with the actor `cli`;
- restarting the backend signs everyone out (per-process signing secret) —
  just log in again;
- `APP_SESSION_TTL_HOURS` (default 12) controls the session cookie lifetime.

## 4. Tests

Backend tests always create throwaway SQLite databases in a temp directory —
they never touch `backend/data/app.db`.

```bash
cd backend
python3 -m pytest
python3 -m ruff check app tests scripts migrations
```

Frontend:

```bash
cd frontend
npm run test        # Vitest, single run
npm run test:watch  # watch mode
npm run typecheck
```

### E2E (Playwright, real browser)

```bash
cd backend
python3 -m pip install playwright
python3 -m playwright install chromium
# Linux without the system libraries: `sudo python3 -m playwright install-deps chromium`
python3 -m pytest e2e
```

What the E2E run does:

- starts its own backend on port 8011 with a throwaway SQLite database (real
  migrations applied) and its own Vite dev server on port 5174 with the proxy
  pointed at that backend;
- runs the full lifecycle in a real Chromium: create asset → assign → repair
  with downtime → complete → verify status/history/audit → export;
- writes screenshots to `docs/evidence/e2e-*.png`;
- tears everything down by process group (no orphan processes), and never
  contacts the development servers on 5173/8000 or the demo database.

Screenshots of the running demo app (read-only pages only):

```bash
cd backend
python3 scripts/capture_evidence.py    # writes docs/evidence/demo-*.png
```

## 5. Backup & restore (SQLite)

Backup while no writer is active (single-operator, so usually trivially true):

```bash
sqlite3 backend/data/app.db ".backup 'backup-$(date +%F).db'"
# or, without the sqlite3 CLI:
cp backend/data/app.db backup.db     # stop the backend first for a clean copy
```

Restore:

```bash
cp backup.db backend/data/app.db
```

The `.db-wal`/`.db-shm` sidecar files belong to a live database; copy the
main file only after the server has stopped, or use the `.backup` command.

**Warning:** deleting `backend/data/app.db` deletes your inventory. The
project will never do this automatically; if you want a fresh start, delete it
yourself after confirming you have no data you need.

## 6. Troubleshooting

| Symptom | Cause & fix |
|---|---|
| `RuntimeError: Database schema is not initialized` | Run `python3 -m alembic upgrade head` from `backend/`. |
| `sqlalchemy.exc.OperationalError: unable to open database file` | The parent directory is unwritable; check `APP_DB_PATH`. |
| `UNIQUE constraint failed: assets.asset_tag` | The tag already exists (normalized). Pick another. |
| Frontend shows "Cannot reach the server" | The backend isn't running on 127.0.0.1:8000, or you opened the built `dist/` directly without a proxy. |
| Port already in use | Change `--port` for uvicorn and the proxy target in `frontend/vite.config.ts` accordingly. |

## 7. Running in the Arena sandbox (notes)

Installed packages (`pip` site-packages, `node_modules`) are not persisted
between sandbox sessions — only workspace files are. Re-run:

```bash
cd backend && python3 -m pip install -e ".[dev]"
cd frontend && npm install
```

The database file `backend/data/app.db` and all source files persist.
The frontend dev server binds `0.0.0.0` there because the preview proxy
requires it; the backend stays on loopback, and the preview is still a demo
surface for synthetic data only — not an authenticated deployment.
