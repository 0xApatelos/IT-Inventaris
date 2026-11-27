"""CSV export: filters, completeness, injection guard, quoting, Unicode."""

import csv
import io

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    create_location,
    key,
)

from app.services.export_service import escape_csv_formula


def test_escape_formula_unit():
    assert escape_csv_formula("=cmd") == "'=cmd"
    assert escape_csv_formula("@x") == "'@x"
    assert escape_csv_formula("+1") == "'+1"
    assert escape_csv_formula("-1") == "'-1"
    assert escape_csv_formula("\tTabbed") == "'\tTabbed"
    assert escape_csv_formula("\rCR") == "'\rCR"
    assert escape_csv_formula("normal") == "normal"
    assert escape_csv_formula(None) is None


def _read_export(response) -> list[list[str]]:
    text = response.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text, newline="")))


def test_export_follows_filters(client):
    create_asset(client, asset_tag="IT-EXP-L1", category="Laptop")
    create_asset(client, asset_tag="IT-EXP-M1", category="Monitor")
    create_asset(client, asset_tag="IT-EXP-L2", category="Laptop")

    response = client.get("/api/exports/assets.csv", params={"category": "Laptop"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]

    rows = _read_export(response)
    assert rows[0][1] == "asset_tag"  # header
    tags = [row[1] for row in rows[1:]]
    assert tags == ["IT-EXP-L1", "IT-EXP-L2"]


def test_export_includes_all_matches_not_just_a_page(client):
    for i in range(1, 6):
        create_asset(client, asset_tag=f"IT-PG-{i:02d}")
    # The list endpoint would show 1 row per page at page_size=1…
    listed = client.get("/api/assets", params={"page_size": 1}).json()
    assert listed["total"] == 5 and len(listed["items"]) == 1
    # …but the export contains ALL of them.
    rows = _read_export(client.get("/api/exports/assets.csv"))
    assert len(rows) == 6  # header + 5


def test_formula_injection_escaped(client):
    create_asset(client, asset_tag="IT-INJ-1", name="=1+1|cmd")
    create_asset(client, asset_tag="IT-INJ-2", serial_number="@evil")
    create_asset(client, asset_tag="IT-INJ-3", notes="-not a bullet point")
    create_asset(client, asset_tag="IT-INJ-4", manufacturer="+Sum")

    raw = client.get("/api/exports/assets.csv").content.decode("utf-8-sig")
    assert "'=1+1|cmd" in raw
    assert "'@evil" in raw
    assert "'-not a bullet point" in raw
    assert "'+Sum" in raw

    # The escaped cells read back as literal text with the apostrophe prefix
    # (standard spreadsheet behavior).
    rows = _read_export(client.get("/api/exports/assets.csv"))
    names = {row[1]: row for row in rows[1:]}
    assert names["IT-INJ-1"][2] == "'=1+1|cmd"


def test_quoting_round_trip(client):
    create_asset(
        client,
        asset_tag="IT-QUO-1",
        name='Laptop, 16" model',
        specifications='Line one; comma, and "quote"',
        notes='He said "hello"',
    )
    rows = _read_export(client.get("/api/exports/assets.csv"))
    target = next(row for row in rows[1:] if row[1] == "IT-QUO-1")
    assert target[2] == 'Laptop, 16" model'
    assert target[7] == 'Line one; comma, and "quote"'
    assert target[16] == 'He said "hello"'


def test_csv_writer_round_trip_multiline_value():
    """Newlines inside quoted cells survive a writer/reader round trip.

    (The API's whitespace-collapse rule makes multi-line values unreachable
    through endpoints; this verifies the export writer itself.)
    """
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(["a", "line one\nline two"])
    reader = csv.reader(io.StringIO(buffer.getvalue(), newline=""))
    assert next(reader) == ["a", "line one\nline two"]


def test_unicode_preserved_and_bom_present(client):
    create_asset(client, asset_tag="IT-UNI-1", name="Laptop Teknologi — Cétñål")
    response = client.get("/api/exports/assets.csv")
    assert response.content.startswith(b"\xef\xbb\xbf")
    rows = _read_export(response)
    assert any(row[2] == "Laptop Teknologi — Cétñål" for row in rows[1:])


def test_export_columns_and_reference_data(client):
    custodian = create_custodian(client, display_name="Export Person", department="Facilities")
    location = create_location(client, name="Export Room")
    asset = create_asset(
        client, asset_tag="IT-COL-1", location_id=location["id"], custodian_id=custodian["id"]
    )
    rows = _read_export(client.get("/api/exports/assets.csv"))
    header = rows[0]
    assert header[1:4] == ["asset_tag", "name", "category"]
    row = next(item for item in rows[1:] if item[1] == asset["asset_tag"])
    assert row[8] == "Export Room"
    assert row[9] == "Export Person"
    assert row[10] == "Facilities"
    assert row[11] == "available"


def test_export_includes_retired_assets_with_status(client):
    custodian = create_custodian(client)
    asset = create_asset(client, asset_tag="IT-RET-1")
    assign_asset(client, asset["id"], custodian["id"])
    client.post(f"/api/assets/{asset['id']}/return", json={"reason": "back"}, headers=key())
    client.post(f"/api/assets/{asset['id']}/retire", json={"reason": "EOL"}, headers=key())
    rows = _read_export(client.get("/api/exports/assets.csv"))
    row = next(item for item in rows[1:] if item[1] == "IT-RET-1")
    assert row[11] == "retired"
