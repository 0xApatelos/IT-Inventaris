"""CSV import preview: validation, no DB writes, reference resolution."""

from conftest import (
    IMPORT_HEADER,
    commit_csv,
    create_asset,
    create_custodian,
    create_location,
    csv_content,
    csv_row,
    key,
    preview_csv,
)


def test_template_endpoint_matches_header(client):
    response = client.get("/api/imports/assets/template")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    header_line = response.text.strip()
    assert header_line == IMPORT_HEADER


def test_valid_single_row_preview(client):
    create_location(client, name="Known Room")
    content = csv_content(csv_row(asset_tag="IT-CSV-1", location="Known Room"))
    response = preview_csv(client, content)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["summary"]["total_rows"] == 1
    assert body["summary"]["valid"] == 1
    assert body["summary"]["invalid"] == 0
    row = body["rows"][0]
    assert row["result"] == "valid"
    assert row["location_action"] == "existing"
    assert row["custodian_action"] == "none"
    assert body["preview_token"].startswith("v1:")
    assert len(body["file_sha256"]) == 64


def test_preview_does_not_write_to_database(client):
    create_location(client, name="No Write Room")
    before = client.get("/api/assets").json()["total"]
    locations_before = len(client.get("/api/locations").json())

    content = csv_content(
        csv_row(asset_tag="IT-CSV-NW1", location="No Write Room"),
        csv_row(asset_tag="IT-CSV-NW2", location="Brand New Room"),
    )
    response = preview_csv(client, content)
    assert response.status_code == 200

    after = client.get("/api/assets").json()["total"]
    locations_after = len(client.get("/api/locations").json())
    assert after == before  # no assets created
    assert locations_after == locations_before  # no locations created


def test_unknown_references_marked_new_and_listed(client):
    content = csv_content(
        csv_row(asset_tag="IT-CSV-R1", location="Fresh Room", custodian="New Person")
    )
    body = preview_csv(client, content).json()
    row = body["rows"][0]
    assert row["location_action"] == "new"
    assert row["custodian_action"] == "new"
    assert body["summary"]["new_locations"] == ["Fresh Room"]
    assert body["summary"]["new_custodians"] == ["New Person"]


def test_ambiguous_custodian_name_gets_warning(client):
    create_custodian(client, display_name="Budi Santoso", department="One")
    create_custodian(client, display_name="Budi Santoso", department="Two")
    content = csv_content(csv_row(asset_tag="IT-CSV-A1", location="Room", custodian="budi santoso"))
    body = preview_csv(client, content).json()
    row = body["rows"][0]
    assert row["result"] == "valid"
    assert row["custodian_action"] == "existing"
    assert any("Multiple active custodians" in warning for warning in row["warnings"])


def test_duplicate_tag_within_file_rejected(client):
    content = csv_content(
        csv_row(asset_tag="IT-CSV-D1"),
        csv_row(asset_tag="it-csv-d1", name="Second device"),
    )
    body = preview_csv(client, content).json()
    assert body["rows"][0]["result"] == "valid"
    second = body["rows"][1]
    assert second["result"] == "invalid"
    assert any("duplicate within the file" in error for error in second["errors"])


def test_duplicate_tag_against_database_rejected(client):
    create_asset(client, asset_tag="IT-CSV-EXIST")
    content = csv_content(csv_row(asset_tag=" it-csv-exist "))
    body = preview_csv(client, content).json()
    assert body["rows"][0]["result"] == "invalid"
    assert any("already exists" in error for error in body["rows"][0]["errors"])


def test_header_problems_rejected_structurally(client):
    response = preview_csv(client, b"name,category\nLaptop,Laptop")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "csv_header_invalid"
    assert "asset_tag" in body["error"]["details"]["missing_columns"]
    assert "location" in body["error"]["details"]["missing_columns"]

    unknown = preview_csv(client, csv_content(csv_row(), header=IMPORT_HEADER + ",status"))
    assert unknown.status_code == 422
    assert unknown.json()["error"]["details"]["unknown_columns"] == ["status"]


def test_row_level_validation_errors(client):
    content = csv_content(
        csv_row(asset_tag="bad tag!", name="", category="", location=""),
        csv_row(asset_tag="IT-CSV-V1", condition="excellent"),
        csv_row(asset_tag="IT-CSV-V2", purchase_date="01-02-2026"),
        csv_row(
            asset_tag="IT-CSV-V3",
            purchase_date="2026-05-01",
            warranty_expires_on="2026-04-01",
        ),
        csv_row(asset_tag="IT-CSV-V4", name="x" * 201),
        csv_row(asset_tag="IT-CSV-V5", notes="x" * 2001),
    )
    body = preview_csv(client, content).json()
    results = {row["row_number"]: row for row in body["rows"]}
    assert results[2]["result"] == "invalid"
    assert results[3]["result"] == "invalid"
    assert results[4]["result"] == "invalid"
    assert results[5]["result"] == "invalid"
    assert results[6]["result"] == "invalid"
    assert results[7]["result"] == "invalid"
    # Valid rows (none here) would carry normalized dates:
    assert body["summary"]["valid"] == 0


def test_blank_serial_normalized_and_in_file_duplicate_warned(client):
    content = csv_content(
        csv_row(asset_tag="IT-CSV-S1", serial_number="SN-SAME"),
        csv_row(asset_tag="IT-CSV-S2", serial_number="   "),
        csv_row(asset_tag="IT-CSV-S3", serial_number="sn-same"),
    )
    body = preview_csv(client, content).json()
    assert body["rows"][1]["result"] == "valid"
    assert any("more than once" in warning for warning in body["rows"][2]["warnings"])


def test_structural_failures(client):
    empty = preview_csv(client, b"")
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "csv_empty"

    header_only = preview_csv(client, csv_content())
    assert header_only.status_code == 422
    assert header_only.json()["error"]["code"] == "csv_empty"

    not_utf8 = preview_csv(client, b"\xff\xfe\x00bad")
    assert not_utf8.status_code == 422
    assert not_utf8.json()["error"]["code"] == "unsupported_encoding"


def test_too_many_rows_rejected(client):
    rows = [csv_row(asset_tag=f"IT-BULK-{i:04d}") for i in range(1, 1002)]
    response = preview_csv(client, csv_content(*rows))
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "too_many_rows"
    assert body["error"]["details"]["max_rows"] == 1000


def test_file_too_large_rejected(client):
    big = b"asset_tag,name,category,location\n" + b"x" * (1_000_001)
    response = preview_csv(client, big)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


def test_same_file_same_token_different_file_different_token(client):
    first = csv_content(csv_row(asset_tag="IT-TOK-1"))
    second = csv_content(csv_row(asset_tag="IT-TOK-2"))
    body1 = preview_csv(client, first).json()
    body2 = preview_csv(client, second).json()
    assert body1["preview_token"] != body2["preview_token"]
    # Same content -> same token (the token binds to the content hash).
    again = preview_csv(client, first).json()
    assert again["preview_token"] == body1["preview_token"]


def test_commit_path_reachable_via_helpers(client):
    """Sanity: commit_csv helper builds a working request (errors expected)."""
    content = csv_content(csv_row(asset_tag="IT-CSV-C1"))
    preview = preview_csv(client, content).json()
    token = preview["preview_token"]
    response = commit_csv(client, content, token, key())
    assert response.status_code == 200, response.text
    assert response.json()["created_assets"] == 1
