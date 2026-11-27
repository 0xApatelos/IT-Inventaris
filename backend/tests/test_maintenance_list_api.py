"""Maintenance queue list endpoint: filters, search, sorting, pagination."""

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    start_maintenance,
)
from conftest import create_maintenance as log_maintenance


def test_list_returns_envelope_and_defaults(client):
    asset = create_asset(client)
    log_maintenance(client, asset["id"])
    response = client.get("/api/maintenance")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["page"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["asset"]["asset_tag"] == asset["asset_tag"]


def test_filters_by_status_and_type(client):
    asset = create_asset(client)
    log_maintenance(client, asset["id"], type="inspection")
    other = create_asset(client, asset_tag="IT-TEST-0002")
    repair = log_maintenance(client, other["id"], type="repair", summary="fix")
    start_maintenance(client, repair["id"])

    open_only = client.get("/api/maintenance", params={"status": "open"}).json()
    assert open_only["total"] == 1

    in_progress = client.get("/api/maintenance", params={"status": "in_progress"}).json()
    assert in_progress["total"] == 1

    inspections = client.get("/api/maintenance", params={"type": "inspection"}).json()
    assert inspections["total"] == 1

    assert client.get("/api/maintenance", params={"status": "bogus"}).status_code == 422
    assert client.get("/api/maintenance", params={"type": "bogus"}).status_code == 422


def test_search_matches_asset_tag_and_summary(client):
    custodian = create_custodian(client)
    asset = create_asset(client, asset_tag="IT-QA-777", name="QA Laptop")
    assign_asset(client, asset["id"], custodian["id"])
    log_maintenance(client, asset["id"], summary="Cooling fan replacement")

    assert client.get("/api/maintenance", params={"q": "IT-QA-777"}).json()["total"] == 1
    assert client.get("/api/maintenance", params={"q": "qa laptop"}).json()["total"] == 1
    assert client.get("/api/maintenance", params={"q": "cooling fan"}).json()["total"] == 1
    assert client.get("/api/maintenance", params={"q": "nonexistent"}).json()["total"] == 0


def test_sorting_allowlist(client):
    asset = create_asset(client)
    log_maintenance(client, asset["id"])
    asc = client.get("/api/maintenance", params={"sort": "opened_at", "order": "asc"}).json()
    assert asc["total"] == 1
    assert client.get("/api/maintenance", params={"sort": "evil_column"}).status_code == 422


def test_pagination(client):
    for i in range(1, 4):
        asset = create_asset(client, asset_tag=f"IT-PG-{i:03d}")
        log_maintenance(client, asset["id"], summary=f"issue {i}")

    page = client.get("/api/maintenance", params={"page": 1, "page_size": 2}).json()
    assert page["total"] == 3
    assert page["total_pages"] == 2
    assert len(page["items"]) == 2

    second = client.get("/api/maintenance", params={"page": 2, "page_size": 2}).json()
    assert len(second["items"]) == 1

    beyond = client.get("/api/maintenance", params={"page": 5}).json()
    assert beyond["items"] == []
    assert beyond["total"] == 3


def test_detail_endpoint_embeds_asset_info(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"], summary="Detail check")
    response = client.get(f"/api/maintenance/{record['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["asset"]["name"] == asset["name"]
    assert body["summary"] == "Detail check"

    missing = client.get("/api/maintenance/99999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "maintenance_not_found"
