#!/usr/bin/env python3
"""Capture real screenshots of the RUNNING demo application.

Pages are read-only views. If an operator account exists on the demo
database, the script signs in first so the screenshots show the real
authenticated header — this writes exactly ONE auth.login audit event per
run (documented here on purpose). Without an operator, the script runs in
bootstrap mode and captures the same pages without a signed-in header.

Prerequisites: both servers running (frontend on 5173, backend on 8000) and
`playwright install chromium`.

Usage:
    python scripts/capture_evidence.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BACKEND_DIR = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = BACKEND_DIR.parent / "docs" / "evidence"
BASE_URL = "http://127.0.0.1:5173"

DEMO_OPERATOR = ("demo", "demo-pass-123")

PAGES = [
    ("demo-01-overview.png", "/overview", "Total assets"),
    ("demo-02-asset-list.png", "/assets", "Add asset"),
    ("demo-03-asset-detail-history.png", "/assets/15", "IT-SMOKE-001"),
    ("demo-04-maintenance-queue.png", "/maintenance", "Maintenance queue"),
    ("demo-05-import.png", "/import", "Import assets (CSV)"),
    ("demo-06-audit.png", "/audit", "Audit trail"),
]


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(15000)

        # The login page itself first (read-only view).
        page.goto(f"{BASE_URL}/login")
        page.get_by_text("Sign in").first.wait_for(state="visible")
        page.screenshot(path=str(EVIDENCE_DIR / "demo-07-login.png"), full_page=True)
        print("saved demo-07-login.png")

        # Sign in if the demo operator exists (one auth.login audit event).
        try:
            page.get_by_label("Username").fill(DEMO_OPERATOR[0])
            page.get_by_label("Password").fill(DEMO_OPERATOR[1])
            page.get_by_role("button", name="Sign in").click()
            page.wait_for_url(f"{BASE_URL}/overview", timeout=8000)
            print("signed in as the demo operator")
        except Exception:
            print("no demo operator (bootstrap mode) — capturing without a session")

        for filename, path, marker in PAGES:
            page.goto(f"{BASE_URL}{path}")
            page.get_by_text(marker).first.wait_for(state="visible")
            target = EVIDENCE_DIR / filename
            page.screenshot(path=str(target), full_page=True)
            print(f"saved {target.name}")

        browser.close()
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
