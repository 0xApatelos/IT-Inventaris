"""Initial inventory schema: locations, custodians, assets.

Revision ID: 0001
Revises: None
Create Date: 2026-11-27

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        # COLLATE NOCASE => the unique constraint below is case-insensitive.
        sa.Column("name", sa.String(length=120, collation="NOCASE"), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("name", name="uq_locations_name"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_locations_name_not_empty"),
    )

    op.create_table(
        "custodians",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_tag", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("manufacturer", sa.String(length=120), nullable=True),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("serial_number", sa.String(length=120), nullable=True),
        sa.Column("specifications", sa.String(length=2000), nullable=True),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("custodian_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="available"),
        sa.Column("condition", sa.String(length=20), nullable=False, server_default="unknown"),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("warranty_expires_on", sa.Date(), nullable=True),
        sa.Column("next_maintenance_due_on", sa.Date(), nullable=True),
        sa.Column("notes", sa.String(length=2000), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["location_id"], ["locations.id"], name="fk_assets_location_id_locations"
        ),
        sa.ForeignKeyConstraint(
            ["custodian_id"], ["custodians.id"], name="fk_assets_custodian_id_custodians"
        ),
        sa.UniqueConstraint("asset_tag", name="uq_assets_asset_tag"),
        sa.CheckConstraint(
            "status IN ('available','in_use','under_maintenance','retired')",
            name="ck_assets_status",
        ),
        sa.CheckConstraint(
            "condition IN ('good','fair','poor','unknown')",
            name="ck_assets_condition",
        ),
        sa.CheckConstraint(
            "warranty_expires_on IS NULL OR purchase_date IS NULL "
            "OR warranty_expires_on >= purchase_date",
            name="ck_assets_warranty_not_before_purchase",
        ),
    )

    op.create_index("ix_assets_category", "assets", ["category"])
    op.create_index("ix_assets_condition", "assets", ["condition"])
    op.create_index("ix_assets_status", "assets", ["status"])
    op.create_index("ix_assets_location_id", "assets", ["location_id"])
    op.create_index("ix_assets_custodian_id", "assets", ["custodian_id"])
    op.create_index("ix_assets_serial_number", "assets", ["serial_number"])


def downgrade() -> None:
    op.drop_index("ix_assets_serial_number", table_name="assets")
    op.drop_index("ix_assets_custodian_id", table_name="assets")
    op.drop_index("ix_assets_location_id", table_name="assets")
    op.drop_index("ix_assets_status", table_name="assets")
    op.drop_index("ix_assets_condition", table_name="assets")
    op.drop_index("ix_assets_category", table_name="assets")
    op.drop_table("assets")
    op.drop_table("custodians")
    op.drop_table("locations")
