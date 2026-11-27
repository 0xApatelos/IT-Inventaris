"""Retirement workflow rules."""

from conftest import assign_asset, create_asset, create_custodian, get_history, key
from conftest import create_maintenance as log_maintenance


def test_retire_available_unassigned_asset(client):
    asset = create_asset(client)
    response = client.post(
        f"/api/assets/{asset['id']}/retire", json={"reason": "End of life"}, headers=key()
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["asset"]["status"] == "retired"

    history = get_history(client, asset["id"])
    assert history["status_history"][0]["new_status"] == "retired"
    assert history["status_history"][0]["reason"] == "End of life"

    audit_actions = [row["action"] for row in history["audit"]]
    assert "asset.retire" in audit_actions


def test_retire_rejected_while_custodian_set(client):
    custodian = create_custodian(client)
    asset = create_asset(client, custodian_id=custodian["id"])
    response = client.post(f"/api/assets/{asset['id']}/retire", json={"reason": "x"}, headers=key())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "retire_blocked_custodian"


def test_retire_rejected_while_assigned(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    response = client.post(f"/api/assets/{asset['id']}/retire", json={"reason": "x"}, headers=key())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "retire_blocked_custodian"


def test_retire_rejected_with_active_maintenance(client):
    asset = create_asset(client)
    log_maintenance(client, asset["id"], type="inspection")
    response = client.post(f"/api/assets/{asset['id']}/retire", json={"reason": "x"}, headers=key())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "maintenance_already_active"


def test_retire_after_maintenance_completed_is_allowed(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"])
    client.post(f"/api/maintenance/{record['id']}/start", headers=key())
    client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={"action_taken": "x", "outcome": "y"},
        headers=key(),
    )
    response = client.post(
        f"/api/assets/{asset['id']}/retire", json={"reason": "Beyond repair"}, headers=key()
    )
    assert response.status_code == 200


def test_double_retire_rejected_and_workflows_blocked_afterwards(client):
    asset = create_asset(client)
    custodian = create_custodian(client)
    first = client.post(f"/api/assets/{asset['id']}/retire", json={"reason": "x"}, headers=key())
    assert first.status_code == 200

    second = client.post(f"/api/assets/{asset['id']}/retire", json={"reason": "x"}, headers=key())
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "asset_already_retired"

    assign = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "x"},
        headers=key(),
    )
    assert assign.status_code == 409
    assert assign.json()["error"]["code"] == "asset_retired_readonly"

    maintenance = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "repair", "summary": "x"},
        headers=key(),
    )
    assert maintenance.status_code == 409

    patch = client.patch(f"/api/assets/{asset['id']}", json={"version": 2, "name": "no"})
    assert patch.status_code == 409


def test_retirement_keeps_all_history(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    client.post(f"/api/assets/{asset['id']}/return", json={"reason": "Returned"}, headers=key())
    client.post(
        f"/api/assets/{asset['id']}/retire", json={"reason": "Sold for parts"}, headers=key()
    )

    history = get_history(client, asset["id"])
    # Nothing is deleted on retirement.
    assert [row["operation"] for row in history["assignments"]] == ["return", "assign"]
    assert len(history["status_history"]) == 3
