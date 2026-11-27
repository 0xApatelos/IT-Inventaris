"""Shared pytest fixtures and helpers.

Every test runs against a throwaway SQLite database created by running the
real Alembic migrations — this doubles as a migration smoke test. The user's
database (backend/data/app.db) is never touched by tests.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def build_migrated_app(db_path: Path):
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    command.upgrade(config, "head")
    return create_app(Settings(db_path=str(db_path)))


@pytest.fixture()
def env(tmp_path):
    db_path = tmp_path / "test.db"
    app = build_migrated_app(db_path)
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, db_path=db_path, app=app)


@pytest.fixture()
def client(env):
    return env.client


# ---------------------------------------------------------------- helpers


def key() -> dict:
    """A fresh Idempotency-Key header for one workflow request."""
    return {"Idempotency-Key": f"test-{uuid.uuid4()}"}


def create_location(client, name="Main Office", description=None):
    response = client.post("/api/locations", json={"name": name, "description": description})
    assert response.status_code == 201, response.text
    return response.json()


def create_custodian(client, display_name="Dewi Lestari", department="IT Operations", active=True):
    response = client.post(
        "/api/custodians",
        json={"display_name": display_name, "department": department, "active": active},
    )
    assert response.status_code == 201, response.text
    return response.json()


def asset_payload(**overrides):
    payload = {
        "asset_tag": "IT-TEST-0001",
        "name": "Test Laptop",
        "category": "Laptop",
        "location_id": None,
        "condition": "good",
    }
    payload.update(overrides)
    return payload


def create_asset(client, **overrides):
    body = asset_payload(**overrides)
    if body["location_id"] is None:
        body["location_id"] = create_location(client, name=f"Loc for {body['asset_tag']}")["id"]
    response = client.post("/api/assets", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def assign_asset(client, asset_id, custodian_id, reason="assigned by test"):
    response = client.post(
        f"/api/assets/{asset_id}/assign",
        json={"custodian_id": custodian_id, "reason": reason},
        headers=key(),
    )
    assert response.status_code == 200, response.text
    return response.json()


def start_maintenance(client, record_id):
    response = client.post(f"/api/maintenance/{record_id}/start", headers=key())
    assert response.status_code == 200, response.text
    return response.json()


def create_maintenance(client, asset_id, **overrides):
    payload = {"type": "inspection", "summary": "Quarterly inspection"}
    payload.update(overrides)
    response = client.post(f"/api/assets/{asset_id}/maintenance", json=payload, headers=key())
    assert response.status_code == 201, response.text
    return response.json()["maintenance"]


def get_history(client, asset_id):
    response = client.get(f"/api/assets/{asset_id}/history")
    assert response.status_code == 200, response.text
    return response.json()


def field_errors_of(response) -> dict[str, str]:
    body = response.json()
    field_errors = body["error"]["details"]["field_errors"]
    return {item["field"]: item["message"] for item in field_errors}


# ---------------------------------------------------------------- CSV helpers

IMPORT_HEADER = (
    "asset_tag,name,category,manufacturer,model,serial_number,specifications,"
    "location,custodian,condition,purchase_date,warranty_expires_on,"
    "next_maintenance_due_on,notes"
)


def csv_content(*rows: str, header: str = IMPORT_HEADER) -> bytes:
    return "\n".join([header, *rows]).encode("utf-8")


def csv_row(
    asset_tag="IT-CSV-0001",
    name="CSV Laptop",
    category="Laptop",
    manufacturer="Dell",
    model="Latitude",
    serial_number="",
    specifications="",
    location="Imported Room",
    custodian="",
    condition="good",
    purchase_date="",
    warranty_expires_on="",
    next_maintenance_due_on="",
    notes="",
) -> str:
    """One CSV data line with values quoted where needed (comma-safe)."""
    import csv as _csv
    import io as _io

    buffer = _io.StringIO(newline="")
    writer = _csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        [
            asset_tag,
            name,
            category,
            manufacturer,
            model,
            serial_number,
            specifications,
            location,
            custodian,
            condition,
            purchase_date,
            warranty_expires_on,
            next_maintenance_due_on,
            notes,
        ]
    )
    return buffer.getvalue().rstrip("\n")


def preview_csv(client, content: bytes, *, path: str = "/api/imports/assets/preview"):
    return client.post(
        path,
        content=content,
        headers={"Content-Type": "text/csv"},
    )


def commit_csv(client, content: bytes, token: str, key: str | dict):
    key_value = key["Idempotency-Key"] if isinstance(key, dict) else key
    return client.post(
        "/api/imports/assets/commit",
        content=content,
        headers={
            "Content-Type": "text/csv",
            "X-Preview-Token": token,
            "Idempotency-Key": key_value,
        },
    )
