#!/usr/bin/env python3
"""Seed the database with SYNTHETIC demo data.

- Explicit: run manually with `python scripts/seed_demo.py [db_path]`.
  Nothing is seeded automatically at startup.
- Idempotent: existing locations (by name), custodians (by display name) and
  assets (by asset tag) are skipped, so the script can be re-run safely
  without creating duplicates.
- Never updates or deletes existing rows.
- All devices, serial numbers and people are fictional. This data must not be
  presented as real usage or real inventory.

Usage:
    python scripts/seed_demo.py            # uses APP_DB_PATH or backend/data/app.db
    python scripts/seed_demo.py /tmp/x.db  # explicit database path
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.config import DEFAULT_DB_PATH  # noqa: E402
from app.database import make_engine, make_session_factory  # noqa: E402
from app.models import Asset, Custodian, Location  # noqa: E402

LOCATIONS = [
    {"name": "Main Office (demo)", "description": "Fictional head office, 3rd floor"},
    {"name": "Workshop (demo)", "description": "Repair bench and technical storage"},
    {"name": "Storage Room A (demo)", "description": "Spare devices"},
    {"name": "Branch Office Yogyakarta (demo)", "description": "Fictional branch office"},
]

CUSTODIANS = [
    {"display_name": "Dewi Lestari", "department": "IT Operations"},
    {"display_name": "Budi Santoso", "department": "Finance"},
    {"display_name": "Ayu Prameswari", "department": "Human Resources"},
    {"display_name": "Rizky Hidayat", "department": "IT Operations"},
    {"display_name": "Tiara Wibowo", "department": "Marketing"},
]

# All status values are 'available': operational status transitions arrive with
# the assignment/maintenance workflow milestone (documented limitation).
ASSETS = [
    {
        "asset_tag": "IT-LT-0001",
        "name": "Latitude 5440 Laptop",
        "category": "Laptop",
        "manufacturer": "Dell",
        "model": "Latitude 5440",
        "serial_number": "SN-DEMO-LT-0001",
        "specifications": '14" FHD, i5-1335U, 16GB RAM, 512GB SSD (fictional spec)',
        "location": "Main Office (demo)",
        "custodian": "Dewi Lestari",
        "condition": "good",
        "purchase_date": date(2024, 3, 15),
        "warranty_expires_on": date(2027, 3, 15),
        "next_maintenance_due_on": date(2026, 12, 20),
    },
    {
        "asset_tag": "IT-LT-0002",
        "name": "ThinkPad E14 Gen 5",
        "category": "Laptop",
        "manufacturer": "Lenovo",
        "model": "ThinkPad E14",
        "serial_number": "SN-DEMO-LT-0002",
        "location": "Main Office (demo)",
        "custodian": "Budi Santoso",
        "condition": "good",
        "purchase_date": date(2023, 11, 2),
        "warranty_expires_on": date(2026, 11, 2),
        "next_maintenance_due_on": date(2026, 12, 5),
    },
    {
        "asset_tag": "IT-LT-0003",
        "name": "MacBook Air M2",
        "category": "Laptop",
        "manufacturer": "Apple",
        "model": "MacBook Air",
        "serial_number": "SN-DEMO-LT-0003",
        "location": "Storage Room A (demo)",
        "condition": "fair",
        "purchase_date": date(2023, 2, 10),
        "warranty_expires_on": date(2025, 2, 10),
        "next_maintenance_due_on": date(2026, 10, 5),
        "notes": "Battery health degraded (synthetic demo note)",
    },
    {
        "asset_tag": "IT-DT-0001",
        "name": "OptiPlex 7010 Desktop",
        "category": "Desktop",
        "manufacturer": "Dell",
        "model": "OptiPlex 7010",
        "serial_number": "SN-DEMO-DT-0001",
        "location": "Main Office (demo)",
        "custodian": "Ayu Prameswari",
        "condition": "good",
        "purchase_date": date(2024, 6, 20),
        "warranty_expires_on": date(2027, 6, 20),
    },
    {
        "asset_tag": "IT-DT-0002",
        "name": "ProDesk 400 G9 Desktop",
        "category": "Desktop",
        "manufacturer": "HP",
        "model": "ProDesk 400 G9",
        "serial_number": "SN-DEMO-DT-0002",
        "location": "Workshop (demo)",
        "custodian": "Rizky Hidayat",
        "condition": "poor",
        "purchase_date": date(2022, 8, 1),
        "warranty_expires_on": date(2025, 8, 1),
        "next_maintenance_due_on": date(2026, 12, 1),
        "notes": "Boots intermittently — repair workflow planned (demo)",
    },
    {
        "asset_tag": "IT-MN-0001",
        "name": "UltraSharp U2723QE Monitor",
        "category": "Monitor",
        "manufacturer": "Dell",
        "model": "U2723QE",
        "serial_number": "SN-DEMO-MN-0001",
        "location": "Main Office (demo)",
        "custodian": "Rizky Hidayat",
        "condition": "good",
        "purchase_date": date(2024, 1, 10),
        "warranty_expires_on": date(2027, 1, 10),
    },
    {
        "asset_tag": "IT-MN-0002",
        "name": "ThinkVision T27i Monitor",
        "category": "Monitor",
        "manufacturer": "Lenovo",
        "model": "T27i-30",
        "serial_number": "SN-DEMO-MN-0002",
        "location": "Main Office (demo)",
        "custodian": "Tiara Wibowo",
        "condition": "good",
        "purchase_date": date(2024, 1, 10),
        "warranty_expires_on": date(2026, 12, 15),
    },
    {
        "asset_tag": "IT-MN-0003",
        "name": "E2720HS Monitor",
        "category": "Monitor",
        "manufacturer": "Dell",
        "model": "E2720HS",
        "serial_number": "SN-DEMO-MN-0003",
        "location": "Storage Room A (demo)",
        "condition": "fair",
        "purchase_date": date(2022, 5, 14),
        "warranty_expires_on": date(2024, 5, 14),
    },
    {
        "asset_tag": "IT-PR-0001",
        "name": "LaserJet Pro M404dn Printer",
        "category": "Printer",
        "manufacturer": "HP",
        "model": "M404dn",
        "serial_number": "SN-DEMO-PR-0001",
        "location": "Main Office (demo)",
        "custodian": "Budi Santoso",
        "condition": "fair",
        "purchase_date": date(2023, 7, 22),
        "warranty_expires_on": date(2025, 7, 22),
        "next_maintenance_due_on": date(2026, 10, 18),
    },
    {
        "asset_tag": "IT-NW-0001",
        "name": "hEX RB750Gr3 Router",
        "category": "Network",
        "manufacturer": "MikroTik",
        "model": "RB750Gr3",
        "serial_number": "SN-DEMO-NW-0001",
        "location": "Workshop (demo)",
        "condition": "good",
        "purchase_date": date(2024, 9, 1),
        "warranty_expires_on": date(2026, 9, 1),
    },
    {
        "asset_tag": "IT-SW-0001",
        "name": "CBS350-24T Switch",
        "category": "Network",
        "manufacturer": "Cisco",
        "model": "CBS350-24T-4G",
        "serial_number": "SN-DEMO-NW-0002",
        "location": "Main Office (demo)",
        "condition": "good",
        "purchase_date": date(2024, 9, 1),
        "warranty_expires_on": date(2026, 9, 1),
    },
    {
        "asset_tag": "IT-PJ-0001",
        "name": "EB-X06 Projector",
        "category": "Projector",
        "manufacturer": "Epson",
        "model": "EB-X06",
        "serial_number": "SN-DEMO-PJ-0001",
        "location": "Main Office (demo)",
        "custodian": "Tiara Wibowo",
        "condition": "fair",
        "purchase_date": date(2023, 3, 30),
        "warranty_expires_on": date(2025, 3, 30),
        "next_maintenance_due_on": date(2026, 11, 15),
    },
    {
        "asset_tag": "IT-UP-0001",
        "name": "Back-UPS Pro 1500 UPS",
        "category": "Power",
        "manufacturer": "APC",
        "model": "BR1500MS",
        "serial_number": "SN-DEMO-UP-0001",
        "location": "Workshop (demo)",
        "condition": "poor",
        "purchase_date": date(2021, 12, 5),
        "warranty_expires_on": date(2024, 12, 5),
        "next_maintenance_due_on": date(2026, 10, 1),
        "notes": "Battery replacement scheduled (demo)",
    },
    {
        "asset_tag": "IT-TB-0001",
        "name": "iPad 9th gen Tablet",
        "category": "Tablet",
        "manufacturer": "Apple",
        "model": "iPad 9",
        "serial_number": "SN-DEMO-TB-0001",
        "location": "Storage Room A (demo)",
        "condition": "unknown",
        "notes": "Condition not yet inspected (demo)",
    },
]


def run(db_path: str) -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    command.upgrade(config, "head")

    engine = make_engine(db_path)
    factory = make_session_factory(engine)

    with factory() as session:
        location_ids: dict[str, int] = {}
        for item in LOCATIONS:
            existing = session.scalar(select(Location).where(Location.name == item["name"]))
            if existing is None:
                existing = Location(name=item["name"], description=item["description"])
                session.add(existing)
                session.flush()
                print(f"created location   : {existing.name}")
            else:
                print(f"location exists    : {existing.name} (skipped)")
            location_ids[existing.name] = existing.id

        custodian_ids: dict[str, int] = {}
        for item in CUSTODIANS:
            existing = session.scalar(
                select(Custodian).where(Custodian.display_name == item["display_name"])
            )
            if existing is None:
                existing = Custodian(
                    display_name=item["display_name"], department=item["department"], active=True
                )
                session.add(existing)
                session.flush()
                print(f"created custodian  : {existing.display_name}")
            else:
                print(f"custodian exists   : {existing.display_name} (skipped)")
            custodian_ids[existing.display_name] = existing.id

        created = skipped = 0
        for item in ASSETS:
            if (
                session.scalar(select(Asset).where(Asset.asset_tag == item["asset_tag"]))
                is not None
            ):
                skipped += 1
                continue
            session.add(
                Asset(
                    asset_tag=item["asset_tag"],
                    name=item["name"],
                    category=item["category"],
                    manufacturer=item.get("manufacturer"),
                    model=item.get("model"),
                    serial_number=item.get("serial_number"),
                    specifications=item.get("specifications"),
                    location_id=location_ids[item["location"]],
                    custodian_id=(
                        custodian_ids[item["custodian"]] if item.get("custodian") else None
                    ),
                    status="available",
                    condition=item.get("condition", "unknown"),
                    purchase_date=item.get("purchase_date"),
                    warranty_expires_on=item.get("warranty_expires_on"),
                    next_maintenance_due_on=item.get("next_maintenance_due_on"),
                    notes=item.get("notes"),
                )
            )
            created += 1
        session.commit()
        print(f"assets created: {created}, assets skipped (already present): {skipped}")
        print("Done. All demo data is fictional and synthetic.")


if __name__ == "__main__":
    db_path = sys.argv[1] if len(sys.argv) > 1 else str(DEFAULT_DB_PATH)
    run(db_path)
