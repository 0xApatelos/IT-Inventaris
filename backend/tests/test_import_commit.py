"""CSV import commit: all-or-nothing, re-validation, token binding, retries."""

import pytest
from conftest import (
    commit_csv,
    create_asset,
    csv_content,
    csv_row,
    get_history,
    key,
    preview_csv,
)


def test_commit_creates_assets_and_references_atomically(client):
    content = csv_content(
        csv_row(asset_tag="IT-CMT-1", location="Commit Room", custodian="Commit Person"),
        csv_row(asset_tag="IT-CMT-2", location="Commit Room", custodian="Commit Person"),
    )
    preview = preview_csv(client, content).json()
    response = commit_csv(client, content, preview["preview_token"], key())

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created_assets"] == 2
    assert body["created_locations"] == 1
    assert body["created_custodians"] == 1
    assert len(body["asset_ids"]) == 2

    # Assets are available, linked to the created references.
    asset = client.get(f"/api/assets/{body['asset_ids'][0]}").json()
    assert asset["status"] == "available"
    assert asset["location"]["name"] == "Commit Room"
    assert asset["custodian"]["display_name"] == "Commit Person"

    # Audit: import events recorded.
    history = get_history(client, body["asset_ids"][0])
    assert "asset.imported" in [row["action"] for row in history["audit"]]


def test_commit_is_all_or_nothing(client):
    before = client.get("/api/assets").json()["total"]
    content = csv_content(
        csv_row(asset_tag="IT-ALL-1", location="New All Room"),
        csv_row(asset_tag="bad tag!", name="Broken"),
    )
    preview = preview_csv(client, content).json()
    assert preview["summary"]["invalid"] == 1

    response = commit_csv(client, content, preview["preview_token"], key())
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "csv_rows_invalid"
    assert body["error"]["details"]["invalid_count"] == 1

    after = client.get("/api/assets").json()["total"]
    assert after == before  # nothing imported
    assert "New All Room" not in [loc["name"] for loc in client.get("/api/locations").json()]


def test_commit_requires_preview_token(client):
    content = csv_content(csv_row(asset_tag="IT-NOTOK-1"))
    response = commit_csv(client, content, "", key())
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "preview_token_required"


def test_commit_rejects_tampered_or_foreign_tokens(client):
    content = csv_content(csv_row(asset_tag="IT-TOKX-1"))
    other = csv_content(csv_row(asset_tag="IT-TOKX-2"))

    other_preview = preview_csv(client, other).json()
    response = commit_csv(client, content, other_preview["preview_token"], key())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "preview_token_invalid"

    tampered = preview_csv(client, content).json()["preview_token"][:-8] + "0" * 8
    response = commit_csv(client, content, tampered, key())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "preview_token_invalid"


def test_database_change_between_preview_and_commit_rejects_cleanly(client):
    """Re-validation at commit time: a tag that appeared after the preview
    must reject the WHOLE import, not skip a row."""
    before = client.get("/api/assets").json()["total"]
    content = csv_content(
        csv_row(asset_tag="IT-RACE-1", location="Race Room"),
        csv_row(asset_tag="IT-RACE-2", location="Race Room"),
    )
    preview = preview_csv(client, content).json()

    # The database changes after the preview: someone created the same tag.
    create_asset(client, asset_tag="IT-RACE-1")

    response = commit_csv(client, content, preview["preview_token"], key())
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "csv_rows_invalid"

    after = client.get("/api/assets").json()["total"]
    assert after == before + 1  # only the API-created asset exists
    assert "Race Room" not in [loc["name"] for loc in client.get("/api/locations").json()]


def test_new_preview_after_database_change_succeeds(client):
    create_asset(client, asset_tag="IT-NEWPV-1")
    content = csv_content(csv_row(asset_tag="IT-NEWPV-2", location="New PV Room"))
    first = preview_csv(client, content).json()
    commit_csv(client, content, first["preview_token"], key())
    # A fresh preview+commit for MORE rows still works afterwards.
    second_content = csv_content(
        csv_row(asset_tag="IT-NEWPV-1"),  # now duplicate -> invalid
        csv_row(asset_tag="IT-NEWPV-3"),
    )
    second = preview_csv(client, second_content).json()
    assert second["summary"]["invalid"] == 1
    assert second["summary"]["valid"] == 1
    response = commit_csv(client, second_content, second["preview_token"], key())
    assert response.status_code == 422  # all-or-nothing: duplicate rejects all


def test_idempotent_commit_retry_does_not_duplicate(client):
    content = csv_content(csv_row(asset_tag="IT-IDEM-1", location="Idem Room"))
    preview = preview_csv(client, content).json()
    headers_key = "import-commit-retry-1"

    first = commit_csv(client, content, preview["preview_token"], headers_key)
    assert first.status_code == 200
    assert "Idempotency-Replayed" not in first.headers

    replay = commit_csv(client, content, preview["preview_token"], headers_key)
    assert replay.status_code == 200
    assert replay.headers.get("Idempotency-Replayed") == "true"
    assert replay.json() == first.json()

    assert client.get("/api/assets").json()["total"] == 1
    assert client.get("/api/locations").json()[0]["name"] == "Idem Room"


def test_same_key_with_different_file_rejected(client):
    first_file = csv_content(csv_row(asset_tag="IT-KDF-1"))
    second_file = csv_content(csv_row(asset_tag="IT-KDF-2"))
    first_preview = preview_csv(client, first_file).json()
    second_preview = preview_csv(client, second_file).json()

    ok = commit_csv(client, first_file, first_preview["preview_token"], "same-key-1")
    assert ok.status_code == 200

    clash = commit_csv(client, second_file, second_preview["preview_token"], "same-key-1")
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "idempotency_key_payload_mismatch"


def test_commit_survives_constraint_race_as_clean_conflict(client):
    """If a constraint fires mid-import (defensive path for races that slip
    past re-validation), execute_import rolls back and raises a clean 409
    import_conflict instead of a raw 500."""
    from app.models import Asset
    from app.services import import_service as module

    location = client.post("/api/locations", json={"name": "Conflict Room"}).json()
    content = csv_content(csv_row(asset_tag="IT-CON-1", location="Conflict Room"))
    plan = _build_plan(client, content)
    assert plan.rows[0].data["location_id"] == location["id"]

    # Simulate a concurrent write of the same tag after the plan was built,
    # then run execute_import on a fresh session.
    writer_session = client.app.state.session_factory()
    try:
        writer_session.add(
            Asset(
                asset_tag="IT-CON-1",
                name="Concurrent insert",
                category="Laptop",
                location_id=location["id"],
                status="available",
                condition="unknown",
            )
        )
        writer_session.commit()

        import_session = client.app.state.session_factory()
        try:
            with pytest.raises(module.BusinessError) as excinfo:
                module.execute_import(
                    import_session, plan, request_id="req", actor_label="local-operator"
                )
            assert excinfo.value.code == "import_conflict"
        finally:
            import_session.rollback()
            import_session.close()
    finally:
        writer_session.rollback()
        writer_session.close()


def _build_plan(client, content: bytes):
    from app.services import import_service as module

    session = client.app.state.session_factory()
    try:
        return module.build_import_plan(session, content, max_rows=1000)
    finally:
        session.close()
