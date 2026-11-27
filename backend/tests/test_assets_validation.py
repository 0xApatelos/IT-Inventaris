"""Validation rules: tag normalization/uniqueness, dates, lengths, references."""

from conftest import asset_payload, create_asset, create_custodian, create_location, field_errors_of


def test_asset_tag_normalized_then_unique(client):
    location = create_location(client)
    first = client.post(
        "/api/assets", json=asset_payload(asset_tag=" it-lt-001 ", location_id=location["id"])
    )
    assert first.status_code == 201
    assert first.json()["asset_tag"] == "IT-LT-001"

    duplicate = client.post(
        "/api/assets", json=asset_payload(asset_tag="IT-LT-001", location_id=location["id"])
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "asset_tag_exists"


def test_asset_tag_internal_whitespace_collapsed(client):
    location = create_location(client)
    response = client.post(
        "/api/assets", json=asset_payload(asset_tag="it  lt  002", location_id=location["id"])
    )
    assert response.status_code == 201
    assert response.json()["asset_tag"] == "IT LT 002"


def test_invalid_asset_tags_rejected(client):
    location = create_location(client)
    for tag in ["", "   ", "!bad", "x" * 65]:
        response = client.post(
            "/api/assets", json=asset_payload(asset_tag=tag, location_id=location["id"])
        )
        assert response.status_code == 422, f"tag {tag!r} should be rejected"
        assert "asset_tag" in field_errors_of(response)


def test_blank_serial_becomes_null_and_duplicates_allowed(client):
    location = create_location(client)
    first = client.post(
        "/api/assets",
        json=asset_payload(asset_tag="IT-SN-1", serial_number="   ", location_id=location["id"]),
    )
    assert first.status_code == 201
    assert first.json()["serial_number"] is None  # blank -> None (documented)

    for tag in ("IT-SN-2", "IT-SN-3"):
        response = client.post(
            "/api/assets",
            json=asset_payload(asset_tag=tag, serial_number="SN-DUP", location_id=location["id"]),
        )
        # Serial numbers are NOT unique across manufacturers (documented rule).
        assert response.status_code == 201, response.text
        assert response.json()["serial_number"] == "SN-DUP"


def test_warranty_before_purchase_rejected_on_create(client):
    location = create_location(client)
    response = client.post(
        "/api/assets",
        json=asset_payload(
            location_id=location["id"],
            purchase_date="2026-05-01",
            warranty_expires_on="2026-04-01",
        ),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_date_range"
    assert "warranty_expires_on" in field_errors_of(response)


def test_warranty_equal_to_purchase_allowed(client):
    location = create_location(client)
    response = client.post(
        "/api/assets",
        json=asset_payload(
            location_id=location["id"],
            purchase_date="2026-05-01",
            warranty_expires_on="2026-05-01",
        ),
    )
    assert response.status_code == 201


def test_warranty_before_purchase_rejected_on_patch(client):
    asset = create_asset(client, purchase_date="2026-05-01")
    response = client.patch(
        f"/api/assets/{asset['id']}",
        json={"version": 1, "warranty_expires_on": "2026-04-01"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_date_range"


def test_patch_can_extend_warranty(client):
    asset = create_asset(client, purchase_date="2026-05-01", warranty_expires_on="2027-05-01")
    response = client.patch(
        f"/api/assets/{asset['id']}",
        json={"version": 1, "warranty_expires_on": "2028-01-01"},
    )
    assert response.status_code == 200
    assert response.json()["warranty_expires_on"] == "2028-01-01"


def test_field_length_limits(client):
    location = create_location(client)
    cases = [
        {"name": "x" * 201},
        {"specifications": "x" * 2001},
        {"notes": "x" * 2001},
        {"category": "x" * 101},
    ]
    for overrides in cases:
        response = client.post(
            "/api/assets", json=asset_payload(location_id=location["id"], **overrides)
        )
        assert response.status_code == 422, overrides


def test_unknown_location_rejected(client):
    response = client.post("/api/assets", json=asset_payload(location_id=99999))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unknown_location"
    assert "location_id" in field_errors_of(response)


def test_unknown_custodian_rejected(client):
    location = create_location(client)
    response = client.post(
        "/api/assets", json=asset_payload(location_id=location["id"], custodian_id=99999)
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unknown_custodian"


def test_inactive_custodian_rejected_on_create(client):
    custodian = create_custodian(client)
    location = create_location(client)
    deactivation = client.patch(f"/api/custodians/{custodian['id']}", json={"active": False})
    assert deactivation.status_code == 200

    response = client.post(
        "/api/assets",
        json=asset_payload(location_id=location["id"], custodian_id=custodian["id"]),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "inactive_custodian"


def test_create_rejects_unknown_and_workflow_fields(client):
    location = create_location(client)
    unknown = client.post(
        "/api/assets", json={**asset_payload(location_id=location["id"]), "bogus": 1}
    )
    assert unknown.status_code == 422
    assert "bogus" in field_errors_of(unknown)

    status_field = client.post(
        "/api/assets", json={**asset_payload(location_id=location["id"]), "status": "retired"}
    )
    assert status_field.status_code == 422
    assert "status" in field_errors_of(status_field)


def test_date_only_serialization_round_trip(client):
    location = create_location(client)
    created = create_asset(
        client,
        location_id=location["id"],
        purchase_date="2026-01-05",
        warranty_expires_on="2027-01-05",
    )
    fetched = client.get(f"/api/assets/{created['id']}").json()
    assert fetched["purchase_date"] == "2026-01-05"
    assert fetched["warranty_expires_on"] == "2027-01-05"
