"""Assignment workflow: assign / transfer / return, history, status matrix."""

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    get_history,
    key,
)


def test_assign_moves_asset_to_in_use_and_writes_history(client):
    custodian = create_custodian(client)
    asset = create_asset(client)

    body = assign_asset(client, asset["id"], custodian["id"], reason="New hire setup")

    assert body["asset"]["status"] == "in_use"
    assert body["asset"]["custodian"]["id"] == custodian["id"]
    assert body["asset"]["version"] == 2  # workflow bumps the version
    assert body["assignment"]["operation"] == "assign"
    assert body["assignment"]["previous_custodian"] is None
    assert body["assignment"]["new_custodian"]["display_name"] == "Dewi Lestari"
    assert body["assignment"]["reason"] == "New hire setup"

    history = get_history(client, asset["id"])
    assert len(history["assignments"]) == 1
    assert history["assignments"][0]["operation"] == "assign"
    assert len(history["status_history"]) == 1
    assert history["status_history"][0]["previous_status"] == "available"
    assert history["status_history"][0]["new_status"] == "in_use"


def test_transfer_swaps_custodian_and_keeps_status(client):
    first = create_custodian(client, display_name="First Person")
    second = create_custodian(client, display_name="Second Person")
    asset = create_asset(client)
    assign_asset(client, asset["id"], first["id"])

    response = client.post(
        f"/api/assets/{asset['id']}/transfer",
        json={"custodian_id": second["id"], "reason": "Team move"},
        headers=key(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["asset"]["custodian"]["id"] == second["id"]
    assert body["asset"]["status"] == "in_use"  # unchanged
    assert body["assignment"]["operation"] == "transfer"
    assert body["assignment"]["previous_custodian"]["id"] == first["id"]

    history = get_history(client, asset["id"])
    assert [row["operation"] for row in history["assignments"]] == ["transfer", "assign"]
    assert len(history["status_history"]) == 1  # transfer did not change status


def test_return_clears_custodian_and_sets_available(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])

    response = client.post(
        f"/api/assets/{asset['id']}/return",
        json={"reason": "Project ended"},
        headers=key(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["asset"]["status"] == "available"
    assert body["asset"]["custodian"] is None
    assert body["assignment"]["operation"] == "return"

    history = get_history(client, asset["id"])
    assert [row["operation"] for row in history["assignments"]] == ["return", "assign"]
    statuses = [(row["previous_status"], row["new_status"]) for row in history["status_history"]]
    assert statuses == [("in_use", "available"), ("available", "in_use")]


def test_return_of_spare_keeps_available_without_status_history(client):
    # A spare with a custodian: available + custodian set (allowed at creation).
    custodian = create_custodian(client)
    asset = create_asset(client, custodian_id=custodian["id"])

    response = client.post(
        f"/api/assets/{asset['id']}/return",
        json={"reason": "Custodian left the team"},
        headers=key(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["asset"]["status"] == "available"
    assert body["asset"]["custodian"] is None
    history = get_history(client, asset["id"])
    assert len(history["assignments"]) == 1
    assert history["status_history"] == []  # no actual transition


def test_assign_requires_reason_and_known_active_custodian(client):
    asset = create_asset(client)

    missing_reason = client.post(
        f"/api/assets/{asset['id']}/assign", json={"custodian_id": 1}, headers=key()
    )
    assert missing_reason.status_code == 422

    unknown = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": 99999, "reason": "x"},
        headers=key(),
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "unknown_custodian"

    inactive = create_custodian(client, display_name="Inactive Person")
    client.patch(f"/api/custodians/{inactive['id']}", json={"active": False})
    response = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": inactive["id"], "reason": "x"},
        headers=key(),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "inactive_custodian"


def test_assign_rejected_when_already_assigned(client):
    custodian = create_custodian(client)
    other = create_custodian(client, display_name="Other Person")
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])

    response = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": other["id"], "reason": "x"},
        headers=key(),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "asset_already_assigned"


def test_transfer_rejects_same_custodian_and_unassigned_assets(client):
    custodian = create_custodian(client)
    asset = create_asset(client)

    from_unassigned = client.post(
        f"/api/assets/{asset['id']}/transfer",
        json={"custodian_id": custodian["id"], "reason": "x"},
        headers=key(),
    )
    assert from_unassigned.status_code == 422
    assert from_unassigned.json()["error"]["code"] == "asset_not_assigned"

    assign_asset(client, asset["id"], custodian["id"])
    same = client.post(
        f"/api/assets/{asset['id']}/transfer",
        json={"custodian_id": custodian["id"], "reason": "x"},
        headers=key(),
    )
    assert same.status_code == 422
    assert same.json()["error"]["code"] == "same_custodian"


def test_transfer_rejects_inactive_target_custodian(client):
    first = create_custodian(client)
    second = create_custodian(client, display_name="Will Be Inactive")
    asset = create_asset(client)
    assign_asset(client, asset["id"], first["id"])
    client.patch(f"/api/custodians/{second['id']}", json={"active": False})

    response = client.post(
        f"/api/assets/{asset['id']}/transfer",
        json={"custodian_id": second["id"], "reason": "x"},
        headers=key(),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "inactive_custodian"


def test_in_use_assets_always_have_an_active_custodian(client):
    # The invariant is enforced by the workflows: in_use is only reachable
    # through assign (custodian required) or maintenance completion with an
    # explicit final status validated against the custodian.
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["status"] == "in_use"
    assert current["custodian"] is not None
    assert current["custodian"]["active"] is True


def test_assignment_frozen_while_under_maintenance(client):
    custodian = create_custodian(client)
    other = create_custodian(client, display_name="Other Person")
    asset = create_asset(client, custodian_id=custodian["id"])  # spare with custodian
    record = create_maintenance_downtime(client, asset["id"])

    for endpoint, payload in (
        ("transfer", {"custodian_id": other["id"], "reason": "x"}),
        ("return", {"reason": "x"}),
    ):
        response = client.post(f"/api/assets/{asset['id']}/{endpoint}", json=payload, headers=key())
        assert response.status_code == 409, endpoint
        assert response.json()["error"]["code"] == "asset_under_maintenance"

    # Cleanup: cancel restores the asset so the record ends inactive.
    cancel = client.post(
        f"/api/maintenance/{record['id']}/cancel",
        json={"reason": "Wrong entry"},
        headers=key(),
    )
    assert cancel.status_code == 200


def create_maintenance_downtime(client, asset_id):
    from conftest import create_maintenance

    return create_maintenance(
        client, asset_id, type="repair", summary="Screen replacement", requires_downtime=True
    )
