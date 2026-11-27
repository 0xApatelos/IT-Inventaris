"""E2E: CSV import UPDATE flow through the real UI (v2 slice 2, ADR 0013).

Creates its own asset first (this file shares the session throwaway database
with the lifecycle test, so it uses a dedicated tag), then drives the import
page in update mode: mode toggle → preview with visible diff → commit →
verify the asset and its audit trail in the UI.
"""

from __future__ import annotations

import csv
import io

from conftest import BASE_URL, login, save_evidence
from playwright.sync_api import Page, expect

UPDATE_HEADER = [
    "asset_tag",
    "name",
    "category",
    "manufacturer",
    "model",
    "serial_number",
    "specifications",
    "location",
    "custodian",
    "condition",
    "purchase_date",
    "warranty_expires_on",
    "next_maintenance_due_on",
    "notes",
]


def _csv_row(tag: str, name: str, model: str, notes: str) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([tag, name, "", "", model, "", "", "", "", "", "", "", "", notes])
    writer.writerow([])  # writer needs one row; we return only the first line
    lines = buffer.getvalue().rstrip("\n").split("\n")
    return lines[0]


def test_import_update_e2e(page: Page, tmp_path) -> None:
    # ---------------------------------------------------------------- setup
    # Sign in (enforced mode), then one location + one asset through the UI.
    login(page)
    page.goto(f"{BASE_URL}/locations-custodians")
    page.get_by_label("Name", exact=True).fill("Update Room")
    page.get_by_role("button", name="Add location").click()
    expect(page.get_by_text("Update Room")).to_be_visible()

    page.goto(f"{BASE_URL}/assets/new")
    page.get_by_label("Asset tag").fill("it-e2e-002")
    page.get_by_label("Name", exact=True).fill("Update Target")
    page.get_by_label("Category").fill("Laptop")
    page.get_by_label("Location").select_option(label="Update Room")
    page.get_by_label("Condition").select_option(label="Fair")
    page.get_by_role("button", name="Create asset").click()
    expect(page.get_by_text("IT-E2E-002").first).to_be_visible()

    # ------------------------------------------------------- import update
    csv_path = tmp_path / "updates.csv"
    csv_path.write_text(
        ",".join(UPDATE_HEADER)
        + "\n"
        + _csv_row("IT-E2E-002", "Updated Laptop", "Model Z", "Bulk note from CSV")
        + "\n",
        encoding="utf-8",
    )

    page.goto(f"{BASE_URL}/import")
    page.get_by_role("button", name="Update existing assets").click()
    page.locator('input[aria-label="CSV file to import"]').set_input_files(str(csv_path))
    page.get_by_role("button", name="Preview").click()

    expect(page.get_by_text("Step 2 — Review the preview")).to_be_visible()
    expect(page.locator("li", has_text="name: Update Target → Updated Laptop")).to_be_visible()
    expect(page.locator("li", has_text="model: empty → Model Z")).to_be_visible()
    save_evidence(page, "e2e-06-import-update-preview.png")

    page.get_by_role("button", name="Commit import").click()
    expect(page.get_by_text("Update committed.")).to_be_visible()
    save_evidence(page, "e2e-07-import-update-committed.png")

    # ------------------------------------------------- verify in the UI
    page.get_by_role("link", name="Go to assets").click()
    # In the list only the tag is a link; the name is plain text.
    page.get_by_role("link", name="IT-E2E-002").click()
    expect(page.get_by_text("Updated Laptop").first).to_be_visible()

    # Audit trail: asset.created + asset.updated (source csv_import).
    page.get_by_role("button", name="Audit (2)").click()
    expect(page.get_by_text("asset.updated").first).to_be_visible()
    save_evidence(page, "e2e-08-import-update-audit.png", full_page=True)
