"""Locations & custodians: creation rules, uniqueness, deactivation rule."""

from conftest import create_asset, create_custodian, create_location


def test_location_create_and_case_insensitive_duplicate(client):
    created = create_location(client, name="IT Room", description="3rd floor")
    assert created["name"] == "IT Room"

    duplicate = client.post("/api/locations", json={"name": "it room"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "location_name_exists"


def test_location_validation(client):
    empty = client.post("/api/locations", json={"name": "   "})
    assert empty.status_code == 422

    too_long = client.post("/api/locations", json={"name": "x" * 121})
    assert too_long.status_code == 422

    unknown_field = client.post("/api/locations", json={"name": "OK", "bogus": 1})
    assert unknown_field.status_code == 422


def test_location_patch_and_rename_conflict(client):
    create_location(client, name="Alpha Room")
    second = create_location(client, name="Beta Room")

    updated = client.patch(f"/api/locations/{second['id']}", json={"description": "renamed desc"})
    assert updated.status_code == 200
    assert updated.json()["description"] == "renamed desc"

    conflict = client.patch(f"/api/locations/{second['id']}", json={"name": "Alpha Room"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "location_name_exists"


def test_locations_list_is_sorted_by_name(client):
    create_location(client, name="Zeta")
    create_location(client, name="Alpha")
    names = [item["name"] for item in client.get("/api/locations").json()]
    assert names == sorted(names)


def test_custodian_create_defaults_and_patch(client):
    custodian = create_custodian(client, display_name="Budi Santoso", department="Finance")
    assert custodian["active"] is True

    updated = client.patch(
        f"/api/custodians/{custodian['id']}",
        json={"department": "Facilities", "display_name": "Budi S."},
    )
    assert updated.status_code == 200
    assert updated.json()["department"] == "Facilities"
    assert updated.json()["display_name"] == "Budi S."


def test_custodian_duplicate_display_names_allowed(client):
    create_custodian(client, display_name="Budi Santoso")
    response = create_custodian(client, display_name="Budi Santoso", department="Warehouse")
    assert response["active"] is True  # two people may share a name


def test_custodian_holding_assets_cannot_be_deactivated(client):
    custodian = create_custodian(client)
    location = create_location(client)
    create_asset(client, location_id=location["id"], custodian_id=custodian["id"])

    response = client.patch(f"/api/custodians/{custodian['id']}", json={"active": False})
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "custodian_has_active_assets"
    assert error["details"]["active_asset_count"] == 1

    # Reactivating (or any other change) is fine.
    ok = client.patch(f"/api/custodians/{custodian['id']}", json={"active": True})
    assert ok.status_code == 200


def test_custodian_without_assets_can_be_deactivated(client):
    custodian = create_custodian(client)
    response = client.patch(f"/api/custodians/{custodian['id']}", json={"active": False})
    assert response.status_code == 200
    assert response.json()["active"] is False


def test_custodian_search(client):
    create_custodian(client, display_name="Dewi Lestari")
    create_custodian(client, display_name="Budi Santoso")
    results = client.get("/api/custodians", params={"q": "dewi"}).json()
    assert [item["display_name"] for item in results] == ["Dewi Lestari"]
