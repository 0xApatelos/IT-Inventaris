"""Bulk transfer workflow (v2 slice 4, ADR 0015): move many assets to one
target custodian in one audited, idempotent operation.

Semantics under test (mirror the single transfer):
- only transferable assets move; the rest are SKIPPED with explicit reasons
  (retired / under maintenance / no custodian / already at target);
- hard failures (unknown assets, inactive target) reject the whole call
  BEFORE any write;
- one transaction: every transferred asset gets history + audit rows sharing
  the request id; a replay returns the stored result verbatim.
"""

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    create_location,
    create_maintenance,
    get_history,
    key,
)


def _bulk(client, asset_ids, target_id, reason="bulk move", headers=None):
    return client.post(
        "/api/assets/bulk-transfer",
        json={
            "asset_ids": asset_ids,
            "target_custodian_id": target_id,
            "reason": reason,
        },
        headers=headers or key(),
    )


def _setup(client):
    location = create_location(client, name="Bulk Loc")
    source = create_custodian(client, display_name="Bulk Source")
    target = create_custodian(client, display_name="Bulk Target")
    return location, source, target


def test_bulk_transfer_moves_in_use_assets_and_audits(client):
    location, source, target = _setup(client)
    a1 = create_asset(client, asset_tag="IT-BLK-0001", location_id=location["id"])
    a2 = create_asset(client, asset_tag="IT-BLK-0002", location_id=location["id"])
    assign_asset(client, a1["id"], source["id"])
    assign_asset(client, a2["id"], source["id"])

    response = _bulk(client, [a1["id"], a2["id"]], target["id"], "offboarding batch")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["requested_count"] == 2
    assert body["transferred_count"] == 2
    assert body["skipped_count"] == 0
    assert {item["asset_tag"] for item in body["transferred"]} == {"IT-BLK-0001", "IT-BLK-0002"}
    assert all(
        item["previous_custodian_id"] == source["id"] and item["new_custodian_id"] == target["id"]
        for item in body["transferred"]
    )

    for asset in (a1, a2):
        detail = client.get(f"/api/assets/{asset['id']}").json()
        assert detail["custodian"]["id"] == target["id"]
        assert detail["status"] == "in_use"  # transfer keeps the status
        history = get_history(client, asset["id"])
        # Assignment history is newest-first.
        assert history["assignments"][0]["operation"] == "transfer"
        assert history["assignments"][0]["reason"] == "offboarding batch"
        transfer_events = [e for e in history["audit"] if e["action"] == "asset.transfer"]
        assert len(transfer_events) == 1
        assert transfer_events[0]["before"]["custodian_id"] == source["id"]
        assert transfer_events[0]["after"]["custodian_id"] == target["id"]


def test_bulk_transfer_skips_non_transferable_assets_with_reasons(client):
    location, source, target = _setup(client)
    in_use = create_asset(client, asset_tag="IT-BLK-0003", location_id=location["id"])
    assign_asset(client, in_use["id"], source["id"])

    unassigned = create_asset(client, asset_tag="IT-BLK-0004", location_id=location["id"])
    retired = create_asset(client, asset_tag="IT-BLK-0005", location_id=location["id"])
    from conftest import key as key_header

    retire = client.post(
        f"/api/assets/{retired['id']}/retire", json={"reason": "eol"}, headers=key_header()
    )
    assert retire.status_code == 200, retire.text
    under_maintenance = create_asset(
        client, asset_tag="IT-BLK-0006", location_id=location["id"], condition="fair"
    )
    assign_asset(client, under_maintenance["id"], source["id"])
    create_maintenance(
        client, under_maintenance["id"], type="repair", summary="broken", requires_downtime=True
    )

    response = _bulk(
        client,
        [in_use["id"], unassigned["id"], retired["id"], under_maintenance["id"]],
        target["id"],
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["transferred_count"] == 1
    assert body["skipped_count"] == 3
    reasons = {item["asset_tag"]: item["reason"] for item in body["skipped"]}
    assert "Retired assets are read-only." in reasons["IT-BLK-0005"]
    assert "no custodian to transfer from" in reasons["IT-BLK-0004"]
    assert "under maintenance" in reasons["IT-BLK-0006"]
    # Nothing changed on skipped assets.
    assert client.get(f"/api/assets/{retired['id']}").json()["custodian"] is None


def test_bulk_transfer_skips_assets_already_at_target(client):
    location, source, target = _setup(client)
    already = create_asset(client, asset_tag="IT-BLK-0007", location_id=location["id"])
    assign_asset(client, already["id"], target["id"])
    to_move = create_asset(client, asset_tag="IT-BLK-0008", location_id=location["id"])
    assign_asset(client, to_move["id"], source["id"])

    body = _bulk(client, [already["id"], to_move["id"]], target["id"]).json()

    assert body["transferred_count"] == 1
    assert body["skipped_count"] == 1
    assert body["skipped"][0]["asset_tag"] == "IT-BLK-0007"
    assert "Already assigned" in body["skipped"][0]["reason"]


def test_unknown_assets_reject_everything_before_write(client):
    location, source, target = _setup(client)
    safe = create_asset(client, asset_tag="IT-BLK-0009", location_id=location["id"])
    assign_asset(client, safe["id"], source["id"])

    response = _bulk(client, [safe["id"], 999999], target["id"])

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "unknown_assets"
    assert response.json()["error"]["details"]["missing_asset_ids"] == [999999]
    # The transferable asset in the same request was NOT touched.
    assert client.get(f"/api/assets/{safe['id']}").json()["custodian"]["id"] == source["id"]


def test_inactive_target_custodian_rejected(client):
    location, source, _ = _setup(client)
    inactive = create_custodian(client, display_name="Left Company", active=False)
    asset = create_asset(client, asset_tag="IT-BLK-0010", location_id=location["id"])
    assign_asset(client, asset["id"], source["id"])

    response = _bulk(client, [asset["id"]], inactive["id"])

    assert response.status_code == 422, response.text
    assert client.get(f"/api/assets/{asset['id']}").json()["custodian"]["id"] == source["id"]


def test_duplicate_and_invalid_ids_rejected(client):
    _location, _source, target = _setup(client)
    duplicates = client.post(
        "/api/assets/bulk-transfer",
        json={"asset_ids": [1, 1], "target_custodian_id": target["id"], "reason": "x"},
        headers=key(),
    )
    assert duplicates.status_code == 422

    too_many = client.post(
        "/api/assets/bulk-transfer",
        json={"asset_ids": list(range(1, 103)), "target_custodian_id": target["id"], "reason": "x"},
        headers=key(),
    )
    assert too_many.status_code == 422

    empty = client.post(
        "/api/assets/bulk-transfer",
        json={"asset_ids": [], "target_custodian_id": target["id"], "reason": "x"},
        headers=key(),
    )
    assert empty.status_code == 422


def test_bulk_transfer_replay_is_idempotent(client):
    location, source, target = _setup(client)
    asset = create_asset(client, asset_tag="IT-BLK-0011", location_id=location["id"])
    assign_asset(client, asset["id"], source["id"])
    headers = key()

    first = _bulk(client, [asset["id"]], target["id"], "batch A", headers=headers)
    assert first.status_code == 200
    replay = _bulk(client, [asset["id"]], target["id"], "batch A", headers=headers)
    assert replay.status_code == 200
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert replay.json() == first.json()

    # Exactly one transfer happened (one history row, not two).
    history = get_history(client, asset["id"])
    transfers = [row for row in history["assignments"] if row["operation"] == "transfer"]
    assert len(transfers) == 1  # newest-first list; the replay added nothing


def test_reordered_same_selection_replays(client):
    """Same selection in a different order = same operation (sorted canonical
    payload) → replay, not a second execution."""
    location, source, target = _setup(client)
    a1 = create_asset(client, asset_tag="IT-BLK-0012", location_id=location["id"])
    a2 = create_asset(client, asset_tag="IT-BLK-0013", location_id=location["id"])
    assign_asset(client, a1["id"], source["id"])
    assign_asset(client, a2["id"], source["id"])
    headers = key()

    first = _bulk(client, [a1["id"], a2["id"]], target["id"], "same", headers=headers)
    assert first.status_code == 200
    replay = _bulk(client, [a2["id"], a1["id"]], target["id"], "same", headers=headers)
    assert replay.headers.get("Idempotency-Replayed") == "true"


def test_new_key_same_selection_executes_again_but_transfers_skip(client):
    """A different key means a NEW operation: the second run finds every asset
    already at the target and skips all of them (explicit, audited-free)."""
    location, source, target = _setup(client)
    asset = create_asset(client, asset_tag="IT-BLK-0014", location_id=location["id"])
    assign_asset(client, asset["id"], source["id"])

    first = _bulk(client, [asset["id"]], target["id"], headers=key())
    assert first.json()["transferred_count"] == 1
    second = _bulk(client, [asset["id"]], target["id"], headers=key())
    assert second.json()["transferred_count"] == 0
    assert second.json()["skipped_count"] == 1
    assert "Already assigned" in second.json()["skipped"][0]["reason"]


def test_bulk_transfer_with_session_attributed_to_operator(client):
    from app.services import auth_service

    location, source, target = _setup(client)
    asset = create_asset(client, asset_tag="IT-BLK-0015", location_id=location["id"])
    assign_asset(client, asset["id"], source["id"])
    with client.app.state.session_factory() as session:
        auth_service.create_operator(session, username="bulkop", password="steel-harbor-77")
    login = client.post(
        "/api/auth/login", json={"username": "bulkop", "password": "steel-harbor-77"}
    )
    cookie = {"Cookie": login.headers["set-cookie"].split(";", 1)[0]}

    response = _bulk(
        client, [asset["id"]], target["id"], headers={"Idempotency-Key": "blk-1", **cookie}
    )
    assert response.status_code == 200, response.text

    history = get_history(client, asset["id"])
    transfer_events = [e for e in history["audit"] if e["action"] == "asset.transfer"]
    assert transfer_events[0]["actor_label"] == "bulkop"
    # Newest-first: the bulk transfer row sits above the original assign.
    assert history["assignments"][0]["operation"] == "transfer"
    assert history["assignments"][0]["reason"] == "bulk move"
