"""Idempotency-key behavior on workflow endpoints (ADR 0008)."""

from conftest import create_asset, create_custodian


def test_missing_key_header_rejected(client):
    asset = create_asset(client)
    custodian = create_custodian(client)
    response = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "x"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "idempotency_key_required"


def test_retry_with_same_key_and_payload_replays_without_duplicates(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    headers = {"Idempotency-Key": "retry-same-op-1"}

    first = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "x"},
        headers=headers,
    )
    assert first.status_code == 200
    assert "Idempotency-Replayed" not in first.headers

    replay = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "x"},
        headers=headers,
    )
    assert replay.status_code == 200
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert replay.json() == first.json()

    # No duplicate business rows.
    history = client.get(f"/api/assets/{asset['id']}/history").json()
    assert len(history["assignments"]) == 1
    assert [row["action"] for row in history["audit"]] == ["asset.assign", "asset.created"]

    # The asset was not double-updated.
    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["version"] == 2


def test_same_key_with_different_payload_rejected(client):
    custodian = create_custodian(client)
    other = create_custodian(client, display_name="Second Person")
    asset = create_asset(client)
    headers = {"Idempotency-Key": "same-key-diff-payload"}

    first = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "original reason"},
        headers=headers,
    )
    assert first.status_code == 200

    # Same key but a DIFFERENT endpoint: allowed (keys are scoped per endpoint).
    mismatch_endpoint = client.post(
        f"/api/assets/{asset['id']}/transfer",
        json={"custodian_id": other["id"], "reason": "different endpoint, same key"},
        headers=headers,
    )
    assert mismatch_endpoint.status_code == 200

    # Same key + same endpoint with a DIFFERENT payload: rejected.
    same_endpoint_mismatch = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "changed reason"},
        headers=headers,
    )
    assert same_endpoint_mismatch.status_code == 409
    assert same_endpoint_mismatch.json()["error"]["code"] == "idempotency_key_payload_mismatch"


def test_failed_operation_frees_the_key_for_the_corrected_attempt(client):
    custodian = create_custodian(client)
    inactive = create_custodian(client, display_name="Inactive")
    client.patch(f"/api/custodians/{inactive['id']}", json={"active": False})
    asset = create_asset(client)
    headers = {"Idempotency-Key": "frees-after-failure"}

    failed = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": inactive["id"], "reason": "typo target"},
        headers=headers,
    )
    assert failed.status_code == 422

    # The corrected attempt with the same key succeeds (nothing was stored).
    corrected = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "typo target"},
        headers=headers,
    )
    assert corrected.status_code == 200

    history = client.get(f"/api/assets/{asset['id']}/history").json()
    assert len(history["assignments"]) == 1


def test_maintenance_retry_does_not_duplicate_records(client):
    asset = create_asset(client)
    headers = {"Idempotency-Key": "maintenance-create-retry"}
    payload = {"type": "repair", "summary": "Keyboard replacement", "requires_downtime": True}

    first = client.post(f"/api/assets/{asset['id']}/maintenance", json=payload, headers=headers)
    assert first.status_code == 201
    replay = client.post(f"/api/assets/{asset['id']}/maintenance", json=payload, headers=headers)
    assert replay.status_code == 201
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert replay.json() == first.json()

    history = client.get(f"/api/assets/{asset['id']}/history").json()
    assert len(history["maintenance"]) == 1
