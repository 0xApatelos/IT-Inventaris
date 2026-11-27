"""Audit events: written in the same transaction; rollback removes them."""

import json

from conftest import (
    assign_asset,
    create_asset,
    create_custodian,
    create_location,
    get_history,
    key,
    start_maintenance,
)
from conftest import create_maintenance as log_maintenance


def test_asset_create_and_update_are_audited(client):
    asset = create_asset(client)
    history = get_history(client, asset["id"])
    actions = [row["action"] for row in history["audit"]]
    assert "asset.created" in actions

    client.patch(f"/api/assets/{asset['id']}", json={"version": 1, "name": "Renamed"})
    history = get_history(client, asset["id"])
    updated = next(row for row in history["audit"] if row["action"] == "asset.updated")
    assert updated["before"] == {"name": asset["name"]}
    assert updated["after"] == {"name": "Renamed"}
    assert updated["actor_label"] == "local-operator"
    assert updated["request_id"]  # middleware correlation id present


def test_workflow_audits_include_before_and_after(client):
    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])

    history = get_history(client, asset["id"])
    assign_event = next(row for row in history["audit"] if row["action"] == "asset.assign")
    assert assign_event["before"] == {"custodian_id": None, "status": "available"}
    assert assign_event["after"] == {"custodian_id": custodian["id"], "status": "in_use"}


def test_reference_data_changes_are_audited(client):
    location = create_location(client, name="Audit Room")
    client.patch(f"/api/locations/{location['id']}", json={"description": "3rd floor"})
    custodian = create_custodian(client, display_name="Audit Person")

    # Reference data audit is visible through the asset trail of any asset
    # referencing it only indirectly; here we check the raw table via API by
    # creating an asset in that location and listing its audit trail after an
    # update. (Global audit listing is planned for the overview milestone.)
    create_asset(client, location_id=location["id"], custodian_id=custodian["id"])
    client.patch(f"/api/custodians/{custodian['id']}", json={"department": "New Dept"})
    # The asset's own trail only contains asset events; reference events live
    # under their own entities (verified below via the DB session).
    from sqlalchemy import select

    from app.database import make_engine, make_session_factory
    from app.models import AuditEvent

    factory = make_session_factory(make_engine(str(client.app.state.settings.db_path)))
    with factory() as session:
        actions = session.scalars(select(AuditEvent.action)).all()
    assert "location.created" in actions
    assert "location.updated" in actions
    assert "custodian.created" in actions
    assert "custodian.updated" in actions


def test_noop_patch_does_not_create_audit(client):
    asset = create_asset(client)
    before = get_history(client, asset["id"])
    count_before = len(before["audit"])

    client.patch(f"/api/assets/{asset['id']}", json={"version": 1})
    after = get_history(client, asset["id"])
    assert len(after["audit"]) == count_before  # nothing changed, nothing audited


def test_rollback_removes_partial_history_and_audit(env, client, monkeypatch):
    """A failure in the middle of a workflow must leave NO partial writes."""
    from fastapi.testclient import TestClient

    import app.services.audit_service as audit_service
    from app.database import make_engine, make_session_factory
    from app.models import Asset, AssetStatusHistory, AuditEvent, MaintenanceRecord

    custodian = create_custodian(client)
    asset = create_asset(client)
    assign_asset(client, asset["id"], custodian["id"])
    record = log_maintenance(
        client, asset["id"], type="repair", summary="Cracked screen", requires_downtime=True
    )
    start_maintenance(client, record["id"])

    def explode(*args, **kwargs):
        raise RuntimeError("simulated crash mid-workflow")

    monkeypatch.setattr(audit_service, "record_event", explode)

    # A dedicated client that returns the 500 response instead of re-raising.
    with TestClient(env.app, raise_server_exceptions=False) as crashing_client:
        failed = crashing_client.post(
            f"/api/maintenance/{record['id']}/cancel",
            json={"reason": "should roll back"},
            headers=key(),
        )
    assert failed.status_code == 500
    body = failed.json()
    assert body["error"]["code"] == "internal_error"  # no stack trace leaked

    factory = make_session_factory(make_engine(str(env.db_path)))
    with factory() as session:
        maintenance_status = session.get(MaintenanceRecord, record["id"]).status
        asset_status = session.get(Asset, asset["id"]).status
        status_history_count = len(
            session.query(AssetStatusHistory).filter_by(asset_id=asset["id"]).all()
        )
        cancelled_audits = (
            session.query(AuditEvent).filter_by(action="maintenance.cancelled").count()
        )
        status_audits = (
            session.query(AuditEvent)
            .filter_by(action="asset.status_changed", entity_id=asset["id"])
            .count()
        )

    assert maintenance_status == "in_progress"  # cancel did not stick
    assert asset_status == "under_maintenance"  # no restore happened
    assert status_history_count == 2  # assign + downtime transitions only
    assert cancelled_audits == 0
    assert status_audits == 1  # only the original downtime transition event


def test_audit_payloads_hold_relevant_fields_only(client):
    asset = create_asset(client, notes="internal remark")
    history = get_history(client, asset["id"])
    created = next(row for row in history["audit"] if row["action"] == "asset.created")
    assert set(created["after"].keys()) == {
        "asset_tag",
        "name",
        "category",
        "location_id",
        "custodian_id",
        "status",
        "condition",
    }
    assert "notes" not in created["after"]  # not a full row dump
    assert json.dumps(created)  # serializable
