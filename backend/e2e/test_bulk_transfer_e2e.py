"""E2E: bulk transfer workflow through the real UI (v2 slice 4, ADR 0015).

Creates two assets, assigns both to one custodian, then selects them in the
asset list and moves them to another custodian in ONE audited batch. Shares
the session throwaway database with the other E2E tests (unique tags).
"""

from __future__ import annotations

from conftest import BASE_URL, login, save_evidence
from playwright.sync_api import Page, expect


def _create_asset(page: Page, tag: str, name: str) -> None:
    page.goto(f"{BASE_URL}/assets/new")
    page.get_by_label("Asset tag").fill(tag)
    page.get_by_label("Name", exact=True).fill(name)
    page.get_by_label("Category").fill("Laptop")
    page.get_by_label("Location").select_option(label="Bulk Room")
    page.get_by_label("Condition").select_option(label="Good")
    page.get_by_role("button", name="Create asset").click()
    expect(page.get_by_text(tag.upper()).first).to_be_visible()


def _assign(page: Page, custodian_label: str) -> None:
    """Assign the asset whose DETAIL page is currently open."""
    page.get_by_role("button", name="Assign", exact=True).click()
    dialog = page.get_by_role("dialog", name="Assign asset")
    dialog.get_by_label("New custodian").select_option(label=custodian_label)
    dialog.get_by_label("Reason").fill("initial batch setup")
    dialog.get_by_role("button", name="Assign asset").click()
    expect(page.get_by_text("In use", exact=True).first).to_be_visible()


def test_bulk_transfer_e2e(page: Page) -> None:
    login(page)

    # ----------------------------------------------------------- reference
    page.goto(f"{BASE_URL}/locations-custodians")
    page.get_by_label("Name", exact=True).fill("Bulk Room")
    page.get_by_role("button", name="Add location").click()
    expect(page.get_by_text("Bulk Room")).to_be_visible()
    page.get_by_label("Display name", exact=True).fill("Bulk From")
    page.get_by_role("button", name="Add custodian").click()
    expect(page.get_by_text("Bulk From")).to_be_visible()
    page.get_by_label("Display name", exact=True).fill("Bulk To")
    page.get_by_role("button", name="Add custodian").click()
    expect(page.get_by_text("Bulk To")).to_be_visible()

    # ------------------------------------------------ assets + assignments
    # _create_asset lands on the detail page; assign right there.
    _create_asset(page, "it-e2e-003", "Bulk Laptop One")
    _assign(page, "Bulk From (no department)")
    _create_asset(page, "it-e2e-004", "Bulk Laptop Two")
    _assign(page, "Bulk From (no department)")

    # ------------------------------------------------------------ bulk move
    page.goto(f"{BASE_URL}/assets")
    await_row = page.get_by_role("link", name="IT-E2E-003")
    await_row.wait_for(state="visible")
    page.get_by_label("Select IT-E2E-003").check()
    page.get_by_label("Select IT-E2E-004").check()
    expect(page.get_by_text("2 asset(s) selected on this page.")).to_be_visible()

    page.get_by_role("button", name="Transfer selected…").click()
    dialog = page.get_by_role("dialog", name="Transfer selected assets")
    dialog.get_by_label("Target custodian").select_option(label="Bulk To")
    dialog.get_by_label("Reason").fill("offboarding handover")
    save_evidence(page, "e2e-09-bulk-transfer-dialog.png")
    dialog.get_by_role("button", name="Transfer").click()

    expect(page.get_by_text("Bulk transfer committed: 2 transferred, 0 skipped.")).to_be_visible()
    save_evidence(page, "e2e-10-bulk-transfer-result.png")
    page.get_by_role("button", name="Close").click()

    # ------------------------------------------------------ verify in the UI
    page.get_by_role("link", name="IT-E2E-003").click()
    expect(page.get_by_text("Bulk To").first).to_be_visible()
    page.get_by_role("button", name="Assignments (2)").click()
    expect(page.get_by_text("offboarding handover").first).to_be_visible()
    page.get_by_role("button", name="Audit (3)").click()
    expect(page.get_by_text("asset.transfer").first).to_be_visible()
