"""CSV import UPDATE mode (v2 slice 2, ADR 0013): preview/commit of updates
to existing assets matched by asset_tag.

Policy under test (mirrors the PATCH rules):
- empty cell = leave unchanged; there is no clearing via CSV;
- status and custodian are workflow-only (rejected);
- locations are referenced by name, never created; custodians never created;
- retired assets are read-only;
- the diff is computed against the CURRENT asset state at commit time.
"""

import csv as _csv
import io as _io

from conftest import (
    create_asset,
    create_custodian,
    create_location,
    csv_content,
    preview_csv,
)

UPDATE_COLUMNS = (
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
)


def update_row(tag, **cells):
    """One CSV data line; every column defaults to empty (= unchanged)."""
    values = {col: "" for col in UPDATE_COLUMNS}
    values.update(cells)
    values["asset_tag"] = tag
    buffer = _io.StringIO(newline="")
    writer = _csv.writer(buffer, lineterminator="\n")
    writer.writerow([values[col] for col in UPDATE_COLUMNS])
    return buffer.getvalue().rstrip("\n")


def preview_update(client, rows):
    return preview_csv(
        client, csv_content(*rows), path="/api/imports/assets/updates/preview"
    ).json()


# ------------------------------------------------------------------ preview


def test_preview_update_shows_diff_against_current_state(client):
    location = create_location(client, name="Upd Loc")
    create_asset(
        client,
        asset_tag="IT-UPD-0001",
        name="Old Name",
        category="Laptop",
        location_id=location["id"],
        condition="fair",
    )

    body = preview_update(
        client,
        [update_row("it-upd-0001", name="New Name", condition="good", notes="Bulk refresh")],
    )

    assert body["summary"] == {
        "total_rows": 1,
        "valid": 1,
        "invalid": 0,
        "warning_count": 0,
        "update_count": 1,
        "no_change_count": 0,
    }
    row = body["rows"][0]
    assert row["result"] == "valid"
    assert row["action"] == "update"
    fields = {(change["field"], change["from"], change["to"]) for change in row["changes"]}
    assert fields == {
        ("name", "Old Name", "New Name"),
        ("condition", "fair", "good"),
        ("notes", None, "Bulk refresh"),
    }
    assert body["preview_token"]


def test_preview_update_empty_cells_mean_unchanged(client):
    location = create_location(client, name="Upd Loc 2")
    create_asset(client, asset_tag="IT-UPD-0002", location_id=location["id"])

    body = preview_update(client, [update_row("IT-UPD-0002", model="ProDesk 400")])

    row = body["rows"][0]
    assert row["result"] == "valid"
    assert len(row["changes"]) == 1
    assert row["changes"][0] == {"field": "model", "from": None, "to": "ProDesk 400"}


def test_preview_update_no_change_row_is_valid_with_warning(client):
    location = create_location(client, name="Upd Loc 3")
    created = create_asset(
        client, asset_tag="IT-UPD-0003", location_id=location["id"], condition="unknown"
    )

    body = preview_update(
        client, [update_row("IT-UPD-0003", name=created["name"], condition="unknown")]
    )

    row = body["rows"][0]
    assert row["result"] == "valid"
    assert row["action"] == "none"
    assert row["changes"] == []
    assert any("no changes" in warning for warning in row["warnings"])
    assert body["summary"]["no_change_count"] == 1


def test_preview_update_unknown_tag_is_invalid(client):
    create_location(client, name="Upd Loc 4")

    body = preview_update(client, [update_row("IT-GHOST-9999", notes="x")])

    row = body["rows"][0]
    assert row["result"] == "invalid"
    assert any("no asset with this tag exists" in error for error in row["errors"])
    assert body["summary"]["invalid"] == 1


def test_preview_update_location_must_exist(client):
    location = create_location(client, name="Upd Loc 5")
    create_asset(client, asset_tag="IT-UPD-0005", location_id=location["id"])

    body = preview_update(client, [update_row("IT-UPD-0005", location="Nonexistent Room")])

    row = body["rows"][0]
    assert row["result"] == "invalid"
    assert any("cannot create locations" in error for error in row["errors"])


def test_preview_update_location_change_resolves_existing(client):
    old_location = create_location(client, name="Upd Loc 6a")
    create_location(client, name="Upd Loc 6b")
    create_asset(client, asset_tag="IT-UPD-0006", location_id=old_location["id"])

    body = preview_update(client, [update_row("IT-UPD-0006", location="Upd Loc 6b")])

    row = body["rows"][0]
    assert row["result"] == "valid"
    assert row["changes"] == [{"field": "location", "from": "Upd Loc 6a", "to": "Upd Loc 6b"}]


def test_preview_update_custodian_change_rejected_workflow_only(client):
    location = create_location(client, name="Upd Loc 7")
    custodian = create_custodian(client, display_name="Current Keeper")
    create_asset(
        client, asset_tag="IT-UPD-0007", location_id=location["id"], custodian_id=custodian["id"]
    )
    create_custodian(client, display_name="Other Keeper")

    body = preview_update(client, [update_row("IT-UPD-0007", custodian="Other Keeper")])

    row = body["rows"][0]
    assert row["result"] == "invalid"
    assert any("workflow action (assign/transfer)" in error for error in row["errors"])


def test_preview_update_same_custodian_ok_unknown_custodian_rejected(client):
    location = create_location(client, name="Upd Loc 8")
    custodian = create_custodian(client, display_name="Steady Keeper")
    create_asset(
        client, asset_tag="IT-UPD-0008", location_id=location["id"], custodian_id=custodian["id"]
    )

    ok = preview_update(client, [update_row("IT-UPD-0008", custodian="Steady Keeper")])
    assert ok["rows"][0]["result"] == "valid"
    assert ok["rows"][0]["changes"] == []

    bad = preview_update(client, [update_row("IT-UPD-0008", custodian="Ghost Keeper")])
    assert bad["rows"][0]["result"] == "invalid"
    assert any("cannot create custodians" in error for error in bad["rows"][0]["errors"])


def test_preview_update_retired_asset_readonly(client):
    location = create_location(client, name="Upd Loc 9")
    created = create_asset(client, asset_tag="IT-UPD-0009", location_id=location["id"])
    from conftest import key

    response = client.post(
        f"/api/assets/{created['id']}/retire", json={"reason": "end of life"}, headers=key()
    )
    assert response.status_code == 200, response.text

    body = preview_update(client, [update_row("IT-UPD-0009", notes="x")])

    row = body["rows"][0]
    assert row["result"] == "invalid"
    assert any("retired" in error for error in row["errors"])


def test_preview_update_serial_owned_by_other_asset_rejected(client):
    location = create_location(client, name="Upd Loc 10")
    create_asset(
        client, asset_tag="IT-UPD-0010", location_id=location["id"], serial_number="SN-OWNED-1"
    )
    create_asset(client, asset_tag="IT-UPD-0011", location_id=location["id"])

    body = preview_update(client, [update_row("IT-UPD-0011", serial_number="SN-OWNED-1")])

    row = body["rows"][0]
    assert row["result"] == "invalid"
    assert any("already belongs to asset IT-UPD-0010" in error for error in row["errors"])


def test_preview_update_own_serial_is_no_change(client):
    location = create_location(client, name="Upd Loc 11")
    create_asset(
        client, asset_tag="IT-UPD-0012", location_id=location["id"], serial_number="SN-MINE"
    )

    body = preview_update(client, [update_row("IT-UPD-0012", serial_number="SN-MINE")])

    assert body["rows"][0]["result"] == "valid"
    assert body["rows"][0]["action"] == "none"


def test_preview_update_warranty_checked_against_effective_purchase(client):
    location = create_location(client, name="Upd Loc 12")
    create_asset(
        client,
        asset_tag="IT-UPD-0013",
        location_id=location["id"],
        purchase_date="2026-01-10",
    )

    body = preview_update(client, [update_row("IT-UPD-0013", warranty_expires_on="2025-01-01")])

    row = body["rows"][0]
    assert row["result"] == "invalid"
    assert any("cannot be earlier than purchase_date" in error for error in row["errors"])


# ------------------------------------------------------------------- commit


def _commit_update(client, rows, token, headers):
    import json as _json

    response = client.post(
        "/api/imports/assets/updates/commit",
        content=csv_content(*rows),
        headers={
            "Content-Type": "text/csv",
            "X-Preview-Token": token,
            **headers,
        },
    )
    assert response.status_code == 200, response.text
    return _json.loads(response.text)


def test_commit_update_applies_changes_versions_and_audit(client):
    location = create_location(client, name="Upd Loc 13")
    created = create_asset(
        client, asset_tag="IT-UPD-0014", location_id=location["id"], condition="fair"
    )
    rows = [update_row("IT-UPD-0014", condition="poor", notes="Screen scratched")]
    preview = preview_update(client, rows)
    from conftest import key

    body = _commit_update(client, rows, preview["preview_token"], key())

    assert body["updated_assets"] == 1
    assert body["unchanged_rows"] == 0
    assert body["asset_ids"] == [created["id"]]

    detail = client.get(f"/api/assets/{created['id']}").json()
    assert detail["condition"] == "poor"
    assert detail["notes"] == "Screen scratched"
    assert detail["version"] == 2  # create=1, csv update bumps to 2

    history = client.get(f"/api/assets/{created['id']}/history").json()
    audit = history["audit"][0]
    assert audit["action"] == "asset.updated"
    assert audit["before"] == {"condition": "fair", "notes": None}
    assert audit["after"]["condition"] == "poor"
    assert audit["after"]["notes"] == "Screen scratched"
    assert audit["after"]["source"] == "csv_import"


def test_commit_update_skips_no_change_rows(client):
    location = create_location(client, name="Upd Loc 14")
    created = create_asset(client, asset_tag="IT-UPD-0015", location_id=location["id"])
    rows = [update_row("IT-UPD-0015", name=created["name"])]
    preview = preview_update(client, rows)
    from conftest import key

    body = _commit_update(client, rows, preview["preview_token"], key())

    assert body["updated_assets"] == 0
    assert body["unchanged_rows"] == 1
    detail = client.get(f"/api/assets/{created['id']}").json()
    assert detail["version"] == 1  # untouched


def test_commit_update_is_all_or_nothing_and_key_not_consumed(client):
    location = create_location(client, name="Upd Loc 15")
    created = create_asset(
        client, asset_tag="IT-UPD-0016", location_id=location["id"], notes="original"
    )
    rows = [
        update_row("IT-UPD-0016", notes="should not land"),
        update_row("IT-GHOST-0001", notes="invalid row"),
    ]
    from conftest import key

    headers = key()
    first = client.post(
        "/api/imports/assets/updates/commit",
        content=csv_content(*rows),
        headers={
            "Content-Type": "text/csv",
            "X-Preview-Token": preview_update(client, rows)["preview_token"],
            **headers,
        },
    )
    assert first.status_code == 422, first.text
    assert first.json()["error"]["code"] == "csv_rows_invalid"

    detail = client.get(f"/api/assets/{created['id']}").json()
    assert detail["notes"] == "original"  # nothing landed
    assert detail["version"] == 1

    # The failed attempt stored no idempotency key: same key + same file
    # re-runs produce and fails again with the same 422.
    second = client.post(
        "/api/imports/assets/updates/commit",
        content=csv_content(*rows),
        headers={
            "Content-Type": "text/csv",
            "X-Preview-Token": preview_update(client, rows)["preview_token"],
            **headers,
        },
    )
    assert second.status_code == 422, second.text
    assert second.headers.get("Idempotency-Replayed") is None


def test_commit_update_rejects_create_preview_token(client):
    location = create_location(client, name="Upd Loc 16")
    create_asset(client, asset_tag="IT-UPD-0017", location_id=location["id"])
    rows = [update_row("IT-UPD-0017", notes="x")]
    from conftest import key

    # A CREATE preview of the same bytes signs scope="create" — it must not
    # authorize the UPDATE commit.
    create_preview = preview_csv(client, csv_content(*rows)).json()
    response = client.post(
        "/api/imports/assets/updates/commit",
        content=csv_content(*rows),
        headers={
            "Content-Type": "text/csv",
            "X-Preview-Token": create_preview["preview_token"],
            **key(),
        },
    )
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "preview_token_invalid"


def test_commit_update_replay_is_idempotent(client):
    location = create_location(client, name="Upd Loc 17")
    created = create_asset(client, asset_tag="IT-UPD-0018", location_id=location["id"])
    rows = [update_row("IT-UPD-0018", model="Model X")]
    preview = preview_update(client, rows)
    from conftest import key

    headers = key()
    first = _commit_update(client, rows, preview["preview_token"], headers)
    second = _commit_update(client, rows, preview["preview_token"], headers)

    assert first == second
    assert second["updated_assets"] == 1

    # Only one audit row (the replay stored its result verbatim).
    history = client.get(f"/api/assets/{created['id']}/history").json()
    updates = [event for event in history["audit"] if event["action"] == "asset.updated"]
    assert len(updates) == 1
    detail = client.get(f"/api/assets/{created['id']}").json()
    assert detail["version"] == 2  # not bumped twice


def test_commit_update_diff_recomputed_at_commit_time(client):
    """Documented behavior (ADR 0013): the diff is recomputed against the
    current state at commit — single-operator last-writer-wins, fully
    audited (before/after show the real transition)."""
    location = create_location(client, name="Upd Loc 18")
    created = create_asset(client, asset_tag="IT-UPD-0019", location_id=location["id"])
    rows = [update_row("IT-UPD-0019", notes="csv value")]
    preview = preview_update(client, rows)
    from conftest import key

    # Someone edits the asset between preview and commit.
    patch = client.patch(
        f"/api/assets/{created['id']}",
        json={"version": 1, "notes": "edited meanwhile"},
    )
    assert patch.status_code == 200, patch.text

    body = _commit_update(client, rows, preview["preview_token"], key())

    assert body["updated_assets"] == 1
    detail = client.get(f"/api/assets/{created['id']}").json()
    assert detail["notes"] == "csv value"
    history = client.get(f"/api/assets/{created['id']}/history").json()
    csv_audit = next(
        event for event in history["audit"] if event["after"].get("source") == "csv_import"
    )
    assert csv_audit["before"] == {"notes": "edited meanwhile"}
    assert csv_audit["after"]["notes"] == "csv value"
