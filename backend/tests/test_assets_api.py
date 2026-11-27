"""API behavior: create, read, patch, conflict handling, error envelope."""

from conftest import asset_payload, create_asset, create_custodian, create_location, field_errors_of


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_asset_returns_201_with_defaults(client):
    location = create_location(client)
    response = client.post(
        "/api/assets", json=asset_payload(asset_tag=" IT-LT-0001 ", location_id=location["id"])
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["asset_tag"] == "IT-LT-0001"  # normalized
    assert body["status"] == "available"  # new assets always start available
    assert body["condition"] == "good"
    assert body["version"] == 1
    assert body["custodian_id"] is None
    import re

    assert re.match(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", body["created_at"]
    )  # UTC, explicit Z
    assert response.headers["Location"].endswith(f"/api/assets/{body['id']}")


def test_get_detail_embeds_location_and_custodian(client):
    location = create_location(client)
    custodian = create_custodian(client)
    asset = create_asset(client, location_id=location["id"], custodian_id=custodian["id"])

    response = client.get(f"/api/assets/{asset['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["location"]["name"] == location["name"]
    assert body["custodian"]["display_name"] == custodian["display_name"]
    assert body["custodian"]["active"] is True


def test_get_missing_asset_returns_404_envelope(client):
    response = client.get("/api/assets/99999")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "asset_not_found"
    assert isinstance(error["message"], str)


def test_patch_updates_fields_and_bumps_version(client):
    asset = create_asset(client)
    response = client.patch(
        f"/api/assets/{asset['id']}",
        json={"version": 1, "name": "Renamed Laptop", "notes": "checked"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Renamed Laptop"
    assert body["version"] == 2
    assert body["updated_at"] >= asset["updated_at"]
    assert body["category"] == asset["category"]  # absent fields stay unchanged


def test_patch_requires_version(client):
    asset = create_asset(client)
    response = client.patch(f"/api/assets/{asset['id']}", json={"name": "No version"})
    assert response.status_code == 422
    assert "version" in field_errors_of(response)


def test_patch_rejects_unknown_fields(client):
    asset = create_asset(client)
    response = client.patch(f"/api/assets/{asset['id']}", json={"version": 1, "colour": "red"})
    assert response.status_code == 422
    assert "colour" in field_errors_of(response)


def test_patch_rejects_status_and_custodian_changes(client):
    # Workflow fields must never change through generic CRUD.
    asset = create_asset(client)
    response_status = client.patch(
        f"/api/assets/{asset['id']}", json={"version": 1, "status": "in_use"}
    )
    assert response_status.status_code == 422
    assert "status" in field_errors_of(response_status)

    response_custodian = client.patch(
        f"/api/assets/{asset['id']}", json={"version": 1, "custodian_id": 3}
    )
    assert response_custodian.status_code == 422
    assert "custodian_id" in field_errors_of(response_custodian)


def test_patch_stale_version_conflict(client):
    asset = create_asset(client)
    first = client.patch(f"/api/assets/{asset['id']}", json={"version": 1, "name": "First update"})
    assert first.status_code == 200

    stale = client.patch(f"/api/assets/{asset['id']}", json={"version": 1, "name": "Stale update"})
    assert stale.status_code == 409
    error = stale.json()["error"]
    assert error["code"] == "version_conflict"
    assert error["details"]["current_version"] == 2
    assert error["details"]["current"]["name"] == "First update"

    # Data is unchanged after the rejected stale write.
    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["name"] == "First update"
    assert current["version"] == 2


def test_patch_clears_optional_fields_with_null_and_empty_string(client):
    asset = create_asset(client, manufacturer="Dell", serial_number="SN-1")
    response = client.patch(f"/api/assets/{asset['id']}", json={"version": 1, "manufacturer": ""})
    assert response.status_code == 200
    assert response.json()["manufacturer"] is None

    response = client.patch(
        f"/api/assets/{asset['id']}", json={"version": 2, "serial_number": None}
    )
    assert response.status_code == 200
    assert response.json()["serial_number"] is None


def test_patch_on_retired_asset_is_rejected(env, client):
    # Retirement workflow arrives in the next milestone; until then the retired
    # state is simulated directly in the database to verify the read-only guard.
    from app.database import make_engine, make_session_factory
    from app.models import Asset

    asset = create_asset(client)
    session_factory = make_session_factory(make_engine(str(env.db_path)))
    with session_factory() as session:
        row = session.get(Asset, asset["id"])
        row.status = "retired"
        session.commit()

    response = client.patch(
        f"/api/assets/{asset['id']}", json={"version": 1, "name": "Should fail"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "asset_retired_readonly"
