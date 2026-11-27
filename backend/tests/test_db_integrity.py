"""Database-level integrity: foreign keys and CHECK constraints are enforced."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.database import make_engine, make_session_factory
from app.models import Asset


def _session_factory(env):
    return make_session_factory(make_engine(str(env.db_path)))


def test_foreign_keys_enforced_on_every_connection(env):
    factory = _session_factory(env)
    with factory() as session:
        session.add(
            Asset(
                asset_tag="IT-FK-1",
                name="FK Probe",
                category="Laptop",
                location_id=99999,  # nonexistent location
                status="available",
                condition="unknown",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_check_constraints_enforced(env):
    factory = _session_factory(env)
    from datetime import date

    from conftest import create_location

    location_id = create_location(env.client, name="Check Loc")["id"]

    with factory() as session:
        session.add(
            Asset(
                asset_tag="IT-CHK-1",
                name="Bad status",
                category="Laptop",
                location_id=location_id,
                status="not_a_status",
                condition="unknown",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()

    with factory() as session:
        session.add(
            Asset(
                asset_tag="IT-CHK-2",
                name="Bad dates",
                category="Laptop",
                location_id=location_id,
                status="available",
                condition="unknown",
                purchase_date=date(2026, 6, 1),
                warranty_expires_on=date(2026, 5, 1),  # earlier than purchase
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
