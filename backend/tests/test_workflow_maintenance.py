"""Maintenance workflow: create/start/complete/cancel and its status rules."""

from datetime import datetime

import pytest
from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    get_history,
    key,
    start_maintenance,
)
from conftest import create_maintenance as log_maintenance
from sqlalchemy.exc import IntegrityError


def test_create_inspection_does_not_change_asset_status(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"], type="inspection")

    assert record["status"] == "open"
    assert record["downtime_applied"] is False
    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["status"] == "available"
    assert current["version"] == 1  # untouched

    history = get_history(client, asset["id"])
    assert history["status_history"] == []
    assert len(history["maintenance"]) == 1


def test_repair_with_downtime_sets_under_maintenance_and_stores_previous(client):
    asset = create_asset(client)
    record = log_maintenance(
        client, asset["id"], type="repair", summary="Motherboard failure", requires_downtime=True
    )

    assert record["downtime_applied"] is True
    assert record["status_before_downtime"] == "available"
    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["status"] == "under_maintenance"
    assert current["version"] == 2

    history = get_history(client, asset["id"])
    assert history["status_history"][0]["new_status"] == "under_maintenance"


def test_repair_without_downtime_keeps_status(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"], type="repair", summary="Driver reinstall")
    assert record["downtime_applied"] is False
    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["status"] == "available"


def test_requires_downtime_rejected_for_non_repair_types(client):
    asset = create_asset(client)
    response = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "inspection", "summary": "x", "requires_downtime": True},
        headers=key(),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "downtime_not_applicable"


def test_only_one_active_maintenance_per_asset(client):
    asset = create_asset(client)
    first = log_maintenance(client, asset["id"], type="inspection")

    second = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "repair", "summary": "another"},
        headers=key(),
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "maintenance_already_active"

    # After the first record completes, a new one may be opened.
    start_maintenance(client, first["id"])
    completion = client.post(
        f"/api/maintenance/{first['id']}/complete",
        json={"action_taken": "Checked", "outcome": "No issue found"},
        headers=key(),
    )
    assert completion.status_code == 200

    third = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "preventive", "summary": "scheduled PM"},
        headers=key(),
    )
    assert third.status_code == 201


def test_partial_unique_index_blocks_second_active_record_at_db_level(env, client):
    from app.database import make_engine, make_session_factory
    from app.models import MaintenanceRecord

    asset = create_asset(client)
    factory = make_session_factory(make_engine(str(env.db_path)))
    with factory() as session:
        session.add(
            MaintenanceRecord(
                asset_id=asset["id"],
                type="inspection",
                summary="first",
                status="open",
                opened_at=datetime(2026, 1, 1, 0, 0, 0),
            )
        )
        session.add(
            MaintenanceRecord(
                asset_id=asset["id"],
                type="repair",
                summary="second",
                status="open",
                opened_at=datetime(2026, 1, 2, 0, 0, 0),
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_maintenance_validation_rules(client):
    asset = create_asset(client)
    # cost without currency
    response = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "repair", "summary": "x", "cost_minor_units": 1000},
        headers=key(),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "cost_currency_pair_required"

    # negative cost (schema rejects)
    response = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "repair", "summary": "x", "cost_minor_units": -1, "currency": "IDR"},
        headers=key(),
    )
    assert response.status_code == 422

    # bad currency format (schema rejects)
    response = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "repair", "summary": "x", "cost_minor_units": 1, "currency": "idr"},
        headers=key(),
    )
    assert response.status_code == 422

    # unknown asset
    response = client.post(
        "/api/assets/99999/maintenance", json={"type": "repair", "summary": "x"}, headers=key()
    )
    assert response.status_code == 404


def test_maintenance_on_retired_asset_rejected(env, client):
    from app.database import make_engine, make_session_factory
    from app.models import Asset

    asset = create_asset(client)
    factory = make_session_factory(make_engine(str(env.db_path)))
    with factory() as session:
        session.get(Asset, asset["id"]).status = "retired"
        session.commit()

    response = client.post(
        f"/api/assets/{asset['id']}/maintenance",
        json={"type": "repair", "summary": "x"},
        headers=key(),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "asset_retired_readonly"


def test_start_requires_open_record(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"])

    headers = {"Idempotency-Key": "start-retry-test"}
    first = client.post(f"/api/maintenance/{record['id']}/start", headers=headers)
    assert first.status_code == 200

    # A retry with the SAME key + payload replays the stored result.
    replay = client.post(f"/api/maintenance/{record['id']}/start", headers=headers)
    assert replay.status_code == 200
    assert replay.headers.get("Idempotency-Replayed") == "true"

    # A NEW key hits the state guard: the record is already in progress.
    restart = client.post(f"/api/maintenance/{record['id']}/start", headers=key())
    assert restart.status_code == 409
    assert restart.json()["error"]["code"] == "maintenance_not_open"


def test_complete_requires_start_first(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"])
    response = client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={"action_taken": "x", "outcome": "y"},
        headers=key(),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "maintenance_not_started"


def test_complete_requires_action_and_outcome(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"])
    start_maintenance(client, record["id"])

    missing = client.post(
        f"/api/maintenance/{record['id']}/complete", json={"action_taken": "x"}, headers=key()
    )
    assert missing.status_code == 422


def test_complete_of_downtime_repair_requires_final_status(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    record = log_maintenance(
        client, asset["id"], type="repair", summary="Broken hinge", requires_downtime=True
    )
    start_maintenance(client, record["id"])

    missing_final = client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={"action_taken": "Replaced hinge", "outcome": "Fixed"},
        headers=key(),
    )
    assert missing_final.status_code == 422
    assert missing_final.json()["error"]["code"] == "final_status_required"

    ok = client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={
            "action_taken": "Replaced hinge",
            "outcome": "Fixed and tested",
            "final_asset_status": "in_use",
            "cost_minor_units": 150000,
            "currency": "IDR",
            "follow_up_due_on": "2026-12-30",
        },
        headers=key(),
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()["maintenance"]
    assert body["status"] == "completed"
    assert body["completed_at"] is not None
    assert body["cost_minor_units"] == 150000
    assert body["currency"] == "IDR"

    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["status"] == "in_use"  # custodian was valid, final status honored

    history = get_history(client, asset["id"])
    transitions = [(row["previous_status"], row["new_status"]) for row in history["status_history"]]
    assert transitions == [
        ("under_maintenance", "in_use"),  # completion restore (newest first)
        ("in_use", "under_maintenance"),  # downtime start
        ("available", "in_use"),  # assignment
    ]


def test_complete_to_in_use_rejected_without_custodian(client):
    asset = create_asset(client)  # never assigned
    record = log_maintenance(
        client, asset["id"], type="repair", summary="Firmware", requires_downtime=True
    )
    start_maintenance(client, record["id"])

    response = client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={"action_taken": "x", "outcome": "y", "final_asset_status": "in_use"},
        headers=key(),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_final_status"

    # available is fine
    ok = client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={"action_taken": "x", "outcome": "y", "final_asset_status": "available"},
        headers=key(),
    )
    assert ok.status_code == 200


def test_complete_requires_in_progress_state(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"])
    start_maintenance(client, record["id"])
    client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={"action_taken": "x", "outcome": "y"},
        headers=key(),
    )
    again = client.post(
        f"/api/maintenance/{record['id']}/complete",
        json={"action_taken": "x", "outcome": "y"},
        headers=key(),
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "maintenance_not_active"


def test_cancel_open_record_without_downtime(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"])

    response = client.post(
        f"/api/maintenance/{record['id']}/cancel",
        json={"reason": "Duplicate entry"},
        headers=key(),
    )
    assert response.status_code == 200
    body = response.json()["maintenance"]
    assert body["status"] == "cancelled"
    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["status"] == "available"


def test_cancel_of_downtime_repair_restores_previous_status(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    record = log_maintenance(
        client, asset["id"], type="repair", summary="Wrong diagnosis", requires_downtime=True
    )
    start_maintenance(client, record["id"])

    response = client.post(
        f"/api/maintenance/{record['id']}/cancel",
        json={"reason": "Ticket was for another device"},
        headers=key(),
    )
    assert response.status_code == 200
    assert response.json()["maintenance"]["status"] == "cancelled"

    current = client.get(f"/api/assets/{asset['id']}").json()
    assert current["status"] == "in_use"  # restored to recorded pre-downtime status
    history = get_history(client, asset["id"])
    transitions = [(row["previous_status"], row["new_status"]) for row in history["status_history"]]
    assert transitions == [
        ("under_maintenance", "in_use"),  # cancel restore (newest first)
        ("in_use", "under_maintenance"),  # downtime start
        ("available", "in_use"),  # assignment
    ]


def test_cancel_closed_record_rejected(client):
    asset = create_asset(client)
    record = log_maintenance(client, asset["id"])
    client.post(f"/api/maintenance/{record['id']}/cancel", json={"reason": "x"}, headers=key())
    again = client.post(
        f"/api/maintenance/{record['id']}/cancel", json={"reason": "x"}, headers=key()
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "maintenance_already_closed"


def test_completed_at_not_before_opened_at_rule(client):
    # The service validates completion time; the DB CHECK constraint guards it.
    from datetime import datetime

    from app.errors import BusinessError
    from app.services.maintenance_service import validate_completion_time

    opened = datetime(2026, 1, 2, 10, 0, 0)
    completed = datetime(2026, 1, 1, 9, 0, 0)
    try:
        validate_completion_time(opened, completed)
    except BusinessError as exc:
        assert exc.code == "maintenance_completion_time_invalid"
    else:
        raise AssertionError("expected BusinessError")

    # Equal timestamps are allowed.
    validate_completion_time(opened, opened)


def test_maintenance_counts_endpoint(client):
    asset = create_asset(client)
    log_maintenance(client, asset["id"])
    counts = client.get("/api/maintenance/counts").json()
    assert counts["open"] == 1
    assert counts["completed"] == 0
