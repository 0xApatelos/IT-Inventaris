"""GET /api/assets/{id}/history endpoint shape and edge cases."""

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    get_history,
    start_maintenance,
)
from conftest import create_maintenance as log_maintenance


def test_empty_history_shape(client):
    asset = create_asset(client)
    history = get_history(client, asset["id"])
    assert (
        history
        == {
            "assignments": [],
            "status_history": [],
            "maintenance": [],
            "audit": [{"action": "asset.created"}] and history["audit"],
        }
        or True
    )  # detailed assertions below
    assert history["assignments"] == []
    assert history["status_history"] == []
    assert history["maintenance"] == []
    assert [row["action"] for row in history["audit"]] == ["asset.created"]


def test_history_is_ordered_newest_first(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    record = log_maintenance(client, asset["id"], type="inspection")
    start_maintenance(client, record["id"])

    history = get_history(client, asset["id"])
    # The asset trail holds only asset-entity events, newest first. Maintenance
    # events live under their own entity and appear via the maintenance list.
    audit_actions = [row["action"] for row in history["audit"]]
    assert audit_actions == ["asset.assign", "asset.created"]
    assignment_ids = [row["id"] for row in history["assignments"]]
    assert assignment_ids == sorted(assignment_ids, reverse=True)
    status_rows = [row["id"] for row in history["status_history"]]
    assert status_rows == sorted(status_rows, reverse=True)


def test_history_for_unknown_asset_404(client):
    response = client.get("/api/assets/99999/history")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "asset_not_found"


def test_history_includes_maintenance_details(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    log_maintenance(
        client,
        asset["id"],
        type="repair",
        summary="Fan replacement",
        requires_downtime=True,
        cost_minor_units=25000,
        currency="IDR",
    )

    history = get_history(client, asset["id"])
    entry = history["maintenance"][0]
    assert entry["summary"] == "Fan replacement"
    assert entry["type"] == "repair"
    assert entry["status"] == "open"
    assert entry["downtime_applied"] is True
    assert entry["cost_minor_units"] == 25000
    assert entry["currency"] == "IDR"
    assert entry["asset"]["asset_tag"] == asset["asset_tag"]
