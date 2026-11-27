#!/usr/bin/env python3
"""Capture real screenshots of the RUNNING demo application.

Read-only pages only: the script navigates, waits for data, screenshots, and
never performs a write operation against the demo database.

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

PAGES = [
    ("demo-01-overview.png", "/overview", "Total assets"),
    ("demo-02-asset-list.png", "/assets", "Add asset"),
    ("demo-03-asset-detail-history.png", "/assets/15", "IT-SMOKE-001"),
    ("demo-04-maintenance-queue.png", "/maintenance", "Maintenance queue"),
    ("demo-05-import.png", "/import", "Import assets (CSV)"),
]


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(15000)

        for filename, path, marker in PAGES:
            page.goto(f"{BASE_URL}{path}")
            page.get_by_text(marker).first.wait_for(state="visible")
            target = EVIDENCE_DIR / filename
            page.screenshot(path=str(target), full_page=True)
            print(f"saved {target.name}")

        browser.close()
    print("Done. All pages were read-only views of the running demo app.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
