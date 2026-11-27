"""E2E lifecycle (the single required flow, per spec):

1. Create a synthetic asset (after creating its location and custodian via
   the UI).
2. Assign it to the custodian.
3. Report a fault (maintenance record, repair with downtime).
4. Start the repair.
5. Complete the repair (action + outcome + explicit final status).
6. Verify the final asset status.
7. Inspect the history and audit trail.
8. Export the data.

Runs against a throwaway database and dedicated ports; see conftest.py.
"""

from __future__ import annotations

import csv
import io

from conftest import BASE_URL, login, save_evidence
from playwright.sync_api import Page, expect


def test_asset_lifecycle_e2e(page: Page) -> None:
    # ---------------------------------------------------------------- step -1
    # The app runs in ENFORCED mode (a demo operator exists): sign in first.
    login(page)

    # ---------------------------------------------------------------- step 0
    # Reference data through the Locations & Custodians page.
    page.goto(f"{BASE_URL}/locations-custodians")
    page.get_by_label("Name", exact=True).fill("E2E Room")
    page.get_by_role("button", name="Add location").click()
    expect(page.get_by_text("E2E Room")).to_be_visible()

    page.get_by_label("Display name", exact=True).fill("E2E Person")
    page.get_by_role("button", name="Add custodian").click()
    expect(page.get_by_text("E2E Person")).to_be_visible()
    save_evidence(page, "e2e-01-locations-custodians.png")

    # ---------------------------------------------------------------- step 1
    # Create the synthetic asset through the Add-asset form.
    page.goto(f"{BASE_URL}/assets/new")
    page.get_by_label("Asset tag").fill("it-e2e-001")
    page.get_by_label("Name", exact=True).fill("E2E Laptop")
    page.get_by_label("Category").fill("Laptop")
    page.get_by_label("Location").select_option(label="E2E Room")
    page.get_by_label("Condition").select_option(label="Good")
    page.get_by_label("Purchase date").fill("2026-01-10")
    page.get_by_role("button", name="Create asset").click()

    # The form navigates to the detail page; the tag is normalized client-side.
    expect(page.get_by_text("IT-E2E-001").first).to_be_visible()
    expect(page.get_by_text("Available", exact=True).first).to_be_visible()
    asset_url = page.url
    assert "/assets/" in asset_url

    # ---------------------------------------------------------------- step 2
    # Assign to the custodian (workflow modal).
    page.get_by_role("button", name="Assign", exact=True).click()
    dialog = page.get_by_role("dialog", name="Assign asset")
    dialog.get_by_label("New custodian").select_option(label="E2E Person (no department)")
    dialog.get_by_label("Reason").fill("New hire setup")
    dialog.get_by_role("button", name="Assign asset").click()
    expect(page.get_by_text("In use", exact=True).first).to_be_visible()
    save_evidence(page, "e2e-02-asset-assigned.png")

    # ---------------------------------------------------------------- step 3
    # Report a fault: repair with downtime.
    page.get_by_text("+ Log a maintenance record").click()
    expect(page.get_by_text("IT-E2E-001").first).to_be_visible()
    page.get_by_label("Type").select_option(label="Repair")
    page.get_by_label("Summary").fill("Cracked screen after drop")
    page.get_by_label("Reported issue").fill("Display shows vertical lines")
    page.locator("#maintenance-downtime").check()
    page.get_by_role("button", name="Log maintenance record").click()

    # The record detail page opens.
    expect(page.get_by_role("heading", name="Cracked screen after drop")).to_be_visible()
    expect(page.get_by_text("Under maintenance").first).to_be_visible()
    _ = page.url  # the record detail page is now open

    # ---------------------------------------------------------------- step 4
    page.get_by_role("button", name="Start work").click()
    expect(page.get_by_text("In progress", exact=True).first).to_be_visible()

    # ---------------------------------------------------------------- step 5
    # Complete with action, outcome and an explicit final status.
    page.get_by_role("button", name="Complete…").click()
    complete_dialog = page.get_by_role("dialog", name="Complete maintenance")
    complete_dialog.get_by_label("Action taken").fill("Replaced display assembly")
    complete_dialog.get_by_label("Outcome").fill("Screen verified working, no dead pixels")
    complete_dialog.get_by_label("Final asset status").select_option(label="In use")
    complete_dialog.get_by_role("button", name="Complete maintenance").click()
    expect(page.get_by_text("Completed", exact=True).first).to_be_visible()
    save_evidence(page, "e2e-03-maintenance-completed.png")

    # ---------------------------------------------------------------- step 6
    # Final asset status is back to in_use with its custodian intact.
    page.goto(asset_url)
    expect(page.get_by_text("In use", exact=True).first).to_be_visible()
    expect(page.get_by_text("E2E Person").first).to_be_visible()

    # ---------------------------------------------------------------- step 7
    # History and audit trail: assignments, status transitions, audit actions.
    expect(page.get_by_role("button", name="Assignments (1)")).to_be_visible()
    expect(page.get_by_role("button", name="Status (3)")).to_be_visible()
    expect(page.get_by_role("button", name="Maintenance (1)")).to_be_visible()
    expect(page.get_by_role("button", name="Audit (4)")).to_be_visible()

    page.get_by_role("button", name="Audit (4)").click()
    expect(page.get_by_text("asset.created")).to_be_visible()
    expect(page.get_by_text("asset.assign")).to_be_visible()
    expect(page.get_by_text("asset.status_changed").first).to_be_visible()
    # Attribution: the audit rows carry the signed-in operator, not a label.
    expect(page.get_by_text("demo").first).to_be_visible()
    save_evidence(page, "e2e-04-asset-history-audit.png", full_page=True)

    # Status transitions seen newest-first: the completion restore (with its
    # derived reason) sits above the downtime transition.
    page.get_by_role("button", name="Status (3)").click()
    expect(page.get_by_text("Maintenance #1 completed").first).to_be_visible()
    expect(page.get_by_text("Cracked screen after drop").first).to_be_visible()

    # The maintenance record is linked from the asset trail.
    page.get_by_role("button", name="Maintenance (1)").click()
    page.get_by_role("link", name="Cracked screen after drop").click()
    expect(page.get_by_role("heading", name="Cracked screen after drop")).to_be_visible()
    expect(page.get_by_text("Replaced display assembly")).to_be_visible()

    # ---------------------------------------------------------------- step 8
    # Export follows the filters and downloads ALL matching rows.
    page.goto(f"{BASE_URL}/assets")
    with page.expect_download() as download_info:
        page.get_by_role("link", name="Export CSV").click()
    download = download_info.value
    exported = download.path()
    text = exported.read_bytes().decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    assert rows[0][1] == "asset_tag"
    tags = [row[1] for row in rows[1:]]
    assert "IT-E2E-001" in tags
    target = next(row for row in rows[1:] if row[1] == "IT-E2E-001")
    assert target[11] == "in_use"

    # ---------------------------------------------------------------- bonus
    # The overview reflects the same database.
    page.goto(f"{BASE_URL}/overview")
    expect(page.get_by_text("Total assets")).to_be_visible()
    expect(page.locator("text=In use").first).to_be_visible()
    save_evidence(page, "e2e-05-overview.png", full_page=True)
