"""Global audit endpoint (v2 slice 1, ADR 0012): GET /api/audit."""

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    create_location,
    create_maintenance,
)


def test_lists_events_newest_first(client):
    location = create_location(client, name="Audit Loc")
    asset = create_asset(
        client, asset_tag="IT-AUD-0001", name="Audit Laptop", location_id=location["id"]
    )

    response = client.get("/api/audit")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2  # location.created + asset.created
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["total_pages"] == 1
    assert body["items"][0]["action"] == "asset.created"
    assert body["items"][0]["entity_type"] == "asset"
    assert body["items"][0]["entity_id"] == asset["id"]
    assert body["items"][0]["after"]["asset_tag"] == "IT-AUD-0001"
    assert body["items"][1]["action"] == "location.created"
    # Newest first.
    assert body["items"][0]["occurred_at"] >= body["items"][1]["occurred_at"]


def test_filter_entity_type(client):
    create_location(client, name="Filter Loc")
    create_asset(client, asset_tag="IT-AUD-0002")

    response = client.get("/api/audit", params={"entity_type": "location"})

    assert response.status_code == 200, response.text
    body = response.json()
    # "Loc for IT-AUD-0002" (auto-created by create_asset) + "Filter Loc".
    assert body["total"] == 2
    assert all(item["entity_type"] == "location" for item in body["items"])
    assert all(item["action"] == "location.created" for item in body["items"])


def test_filter_entity_type_and_id(client):
    location = create_location(client, name="Pair Loc")
    asset = create_asset(
        client, asset_tag="IT-AUD-0003", name="Paired Laptop", location_id=location["id"]
    )
    create_asset(client, asset_tag="IT-AUD-0004")  # another asset, another id

    response = client.get("/api/audit", params={"entity_type": "asset", "entity_id": asset["id"]})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["action"] == "asset.created"
    assert body["items"][0]["entity_id"] == asset["id"]


def test_entity_id_without_entity_type_rejected(client):
    create_asset(client, asset_tag="IT-AUD-0005")

    response = client.get("/api/audit", params={"entity_id": 1})

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "invalid_filter_combination"


def test_filter_action(client):
    location = create_location(client, name="Action Loc")
    create_asset(client, asset_tag="IT-AUD-0006", location_id=location["id"])

    response = client.get("/api/audit", params={"action": "asset.created"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["action"] == "asset.created"


def test_unknown_entity_type_rejected(client):
    response = client.get("/api/audit", params={"entity_type": "widget"})

    assert response.status_code == 422, response.text


def test_unknown_action_rejected(client):
    response = client.get("/api/audit", params={"action": "asset.hacked"})

    assert response.status_code == 422, response.text


def test_pagination(client):
    create_location(client, name="Page Loc 1")
    create_location(client, name="Page Loc 2")

    page_one = client.get("/api/audit", params={"page": 1, "page_size": 1}).json()
    page_two = client.get("/api/audit", params={"page": 2, "page_size": 1}).json()
    assert page_one["total"] == 2
    assert page_one["total_pages"] == 2
    assert len(page_one["items"]) == 1
    assert len(page_two["items"]) == 1
    assert page_one["items"][0]["id"] != page_two["items"][0]["id"]

    response = client.get("/api/audit", params={"page_size": 101})
    assert response.status_code == 422, response.text


def test_empty_result_shape(client):
    response = client.get("/api/audit", params={"entity_type": "custodian"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 0
    assert body["items"] == []
    assert body["total_pages"] == 1


def test_workflow_events_are_visible(client):
    location = create_location(client, name="Workflow Loc")
    custodian = create_custodian(client, display_name="Ari Wibowo")
    asset = create_asset(client, asset_tag="IT-AUD-0007", location_id=location["id"])
    assign_asset(client, asset["id"], custodian["id"], reason="onboarding")
    create_maintenance(client, asset["id"], summary="Quarterly check")

    response = client.get("/api/audit", params={"entity_type": "asset", "entity_id": asset["id"]})

    assert response.status_code == 200, response.text
    body = response.json()
    # The maintenance record itself is entity_type=maintenance, so the asset
    # filter shows only the asset-scoped events (inspection ≠ downtime → no
    # asset.status_changed event).
    actions = [item["action"] for item in body["items"]]
    assert actions == ["asset.assign", "asset.created"]
    assign_event = body["items"][0]
    assert assign_event["before"]["status"] == "available"
    assert assign_event["after"]["status"] == "in_use"
    assert assign_event["actor_label"] == "local-operator"


def test_events_remain_paginated_default_20(client):
    for index in range(25):
        create_location(client, name=f"Bulk Loc {index}")

    body = client.get("/api/audit").json()
    assert body["total"] == 25
    assert len(body["items"]) == 20
    assert body["total_pages"] == 2
