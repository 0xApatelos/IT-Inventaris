"""Overview metrics: counts, follow-ups with controlled dates, per-currency costs."""

from datetime import timedelta

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    key,
    start_maintenance,
)
from conftest import create_maintenance as log_maintenance

from app.time_utils import utcnow


def test_empty_database_overview(client):
    body = client.get("/api/overview").json()
    assert body["total_assets"] == 0
    assert body["by_status"] == {
        "available": 0,
        "in_use": 0,
        "under_maintenance": 0,
        "retired": 0,
    }
    assert body["active_maintenance"]["total_active"] == 0
    assert body["maintenance_follow_ups"]["overdue"]["count"] == 0
    assert body["maintenance_follow_ups"]["due_soon"]["count"] == 0
    assert body["warranty"]["expiring_soon"]["count"] == 0
    assert body["warranty"]["expired"] == 0
    assert body["maintenance_costs"] == []


def test_status_and_condition_counts(client):
    custodian = create_custodian(client)
    create_asset(client, asset_tag="IT-OV-1", condition="good")
    used = create_asset(client, asset_tag="IT-OV-2", condition="fair")
    assign_asset(client, used["id"], custodian["id"])

    body = client.get("/api/overview").json()
    assert body["total_assets"] == 2
    assert body["by_status"]["available"] == 1
    assert body["by_status"]["in_use"] == 1
    assert body["by_condition"]["good"] == 1
    assert body["by_condition"]["fair"] == 1


def test_maintenance_follow_ups_with_controlled_dates(client):
    today = utcnow().date()
    overdue = create_asset(
        client, asset_tag="IT-OV-OD", next_maintenance_due_on=str(today - timedelta(days=5))
    )
    _ = overdue
    due_soon = create_asset(
        client, asset_tag="IT-OV-DS", next_maintenance_due_on=str(today + timedelta(days=7))
    )
    _ = due_soon
    far = create_asset(
        client, asset_tag="IT-OV-FAR", next_maintenance_due_on=str(today + timedelta(days=90))
    )
    _ = far

    body = client.get("/api/overview").json()
    assert body["maintenance_follow_ups"]["overdue"]["count"] == 1
    assert body["maintenance_follow_ups"]["overdue"]["items"][0]["asset_tag"] == "IT-OV-OD"
    assert body["maintenance_follow_ups"]["due_soon"]["count"] == 1
    assert body["maintenance_follow_ups"]["due_soon"]["items"][0]["asset_tag"] == "IT-OV-DS"


def test_retired_assets_excluded_from_follow_ups(client):
    today = utcnow().date()
    asset = create_asset(
        client, asset_tag="IT-OV-RET", next_maintenance_due_on=str(today - timedelta(days=1))
    )
    client.post(f"/api/assets/{asset['id']}/retire", json={"reason": "EOL"}, headers=key())
    body = client.get("/api/overview").json()
    assert body["maintenance_follow_ups"]["overdue"]["count"] == 0
    assert body["by_status"]["retired"] == 1


def test_warranty_windows(client):
    today = utcnow().date()
    create_asset(client, asset_tag="IT-OV-W1", warranty_expires_on=str(today + timedelta(days=20)))
    create_asset(client, asset_tag="IT-OV-W2", warranty_expires_on=str(today - timedelta(days=1)))
    create_asset(client, asset_tag="IT-OV-W3", warranty_expires_on=str(today + timedelta(days=365)))
    body = client.get("/api/overview").json()
    assert body["warranty"]["expiring_soon"]["count"] == 1
    assert body["warranty"]["expiring_soon"]["items"][0]["asset_tag"] == "IT-OV-W1"
    assert body["warranty"]["expired"] == 1


def test_costs_grouped_by_currency_never_summed(client):
    asset1 = create_asset(client, asset_tag="IT-OV-C1")
    record1 = log_maintenance(client, asset1["id"], summary="Repair A")
    start_maintenance(client, record1["id"])
    client.post(
        f"/api/maintenance/{record1['id']}/complete",
        json={"action_taken": "x", "outcome": "y", "cost_minor_units": 150000, "currency": "IDR"},
        headers=key(),
    )

    asset2 = create_asset(client, asset_tag="IT-OV-C2")
    record2 = log_maintenance(client, asset2["id"], summary="Repair B")
    start_maintenance(client, record2["id"])
    client.post(
        f"/api/maintenance/{record2['id']}/complete",
        json={"action_taken": "x", "outcome": "y", "cost_minor_units": 500, "currency": "USD"},
        headers=key(),
    )

    body = client.get("/api/overview").json()
    costs = {row["currency"]: row for row in body["maintenance_costs"]}
    assert costs["IDR"]["total_minor_units"] == 150000
    assert costs["USD"]["total_minor_units"] == 500
    assert costs["IDR"]["records"] == 1
    assert costs["USD"]["records"] == 1


def test_active_maintenance_counts(client):
    asset = create_asset(client, asset_tag="IT-OV-AM")
    record = log_maintenance(client, asset["id"])
    start_maintenance(client, record["id"])
    body = client.get("/api/overview").json()
    assert body["active_maintenance"]["open"] == 0
    assert body["active_maintenance"]["in_progress"] == 1
    assert body["active_maintenance"]["total_active"] == 1
