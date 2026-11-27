"""E2E fixtures: a real browser against a REAL server pair on dedicated ports.

Isolation (spec requirement: never touch the user's database):
- the backend subprocess runs with APP_DB_PATH pointing at a throwaway SQLite
  file, migrated with the real Alembic migrations;
- the frontend dev server is started on a dedicated port with its proxy
  pointed at the E2E backend (E2E_BACKEND_PORT / E2E_FRONTEND_PORT env vars,
  supported by frontend/vite.config.ts);
- the developer's running servers (5173/8000) are never contacted.

Run:  cd backend && python3 -m pytest e2e
Requires: `playwright install chromium` once (see docs/setup/setup.md).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from playwright.sync_api import Page, expect, sync_playwright

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
FRONTEND_DIR = REPO_DIR / "frontend"
EVIDENCE_DIR = REPO_DIR / "docs" / "evidence"

BACKEND_PORT = 8011
FRONTEND_PORT = 5174
BASE_URL = f"http://127.0.0.1:{FRONTEND_PORT}"


def _wait_for(url: str, timeout_s: float, what: str) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status < 500:
                    return
        except (urllib.error.URLError, ConnectionError, OSError):
            pass
        time.sleep(0.3)
    raise RuntimeError(f"{what} did not become ready at {url} within {timeout_s}s")


def _free_port(port: int) -> None:
    # SO_REUSEADDR mirrors what uvicorn does, so TIME_WAIT sockets from a
    # previous run do not produce false "in use" failures.
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError as exc:
        pytest.fail(f"Port {port} is already in use ({exc}); stop the process using it.")
    finally:
        sock.close()


@pytest.fixture(scope="session")
def server_pair(tmp_path_factory):
    """Start backend (temp DB) + frontend dev server; yield the base URL."""
    _free_port(BACKEND_PORT)
    _free_port(FRONTEND_PORT)

    db_path = tmp_path_factory.mktemp("e2e") / "e2e.db"
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    command.upgrade(config, "head")

    # Provision the demo operator through the real CLI (ADR 0014): the app
    # then runs in ENFORCED mode and the E2E flows must sign in first.
    subprocess.run(
        [
            sys.executable,
            "scripts/create_operator.py",
            "--username",
            "demo",
            "--display-name",
            "Demo Operator",
            "--password-stdin",
        ],
        cwd=BACKEND_DIR,
        env={**os.environ, "APP_DB_PATH": str(db_path)},
        input=b"demo-pass-123\n",
        check=True,
        stdout=subprocess.DEVNULL,
    )

    backend_env = dict(os.environ)
    backend_env["APP_DB_PATH"] = str(db_path)
    backend_env["APP_LOG_LEVEL"] = "WARNING"
    backend = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(BACKEND_PORT),
        ],
        cwd=BACKEND_DIR,
        env=backend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        # Own process group: teardown kills the whole tree (npm spawns node
        # as a child process; plain terminate() would orphan it).
        start_new_session=True,
    )
    frontend_env = dict(os.environ)
    frontend_env["E2E_BACKEND_PORT"] = str(BACKEND_PORT)
    frontend = subprocess.Popen(
        ["npm", "run", "dev", "--", "--port", str(FRONTEND_PORT), "--strictPort"],
        cwd=FRONTEND_DIR,
        env=frontend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )

    try:
        _wait_for(f"http://127.0.0.1:{BACKEND_PORT}/api/health", 30, "E2E backend")
        _wait_for(f"http://127.0.0.1:{FRONTEND_PORT}/", 60, "E2E frontend")
        yield BASE_URL
    finally:
        for process in (frontend, backend):
            try:
                os.killpg(process.pid, 15)  # SIGTERM the group
            except ProcessLookupError:
                pass
        for process in (frontend, backend):
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, 9)  # SIGKILL the group
                except ProcessLookupError:
                    pass


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture()
def page(browser, server_pair):
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.set_default_timeout(15000)
    yield page
    context.close()


def login(page: Page) -> None:
    """Sign in as the provisioned demo operator (enforced mode)."""
    page.goto(f"{BASE_URL}/login")
    page.get_by_label("Username").fill("demo")
    page.get_by_label("Password").fill("demo-pass-123")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_text("Demo Operator")).to_be_visible()


def save_evidence(page: Page, name: str, full_page: bool = False) -> Path:
    path = EVIDENCE_DIR / name
    page.screenshot(path=str(path), full_page=full_page)
    return path
