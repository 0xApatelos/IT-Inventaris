"""Operational workflows: assignment, maintenance, status history, audit,
idempotency.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-27

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assignment_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("operation", sa.String(length=20), nullable=False),
        sa.Column("previous_custodian_id", sa.Integer(), nullable=True),
        sa.Column("new_custodian_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["assets.id"], name="fk_assignment_history_asset_id_assets"
        ),
        sa.ForeignKeyConstraint(
            ["previous_custodian_id"],
            ["custodians.id"],
            name="fk_assignment_history_previous_custodian_id",
        ),
        sa.ForeignKeyConstraint(
            ["new_custodian_id"],
            ["custodians.id"],
            name="fk_assignment_history_new_custodian_id",
        ),
        sa.CheckConstraint(
            "operation IN ('assign','transfer','return')",
            name="ck_assignment_history_operation",
        ),
    )
    op.create_index("ix_assignment_history_asset_id", "assignment_history", ["asset_id"])
    op.create_index("ix_assignment_history_changed_at", "assignment_history", ["changed_at"])

    op.create_table(
        "maintenance_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("summary", sa.String(length=300), nullable=False),
        sa.Column("reported_issue", sa.String(length=1000), nullable=True),
        sa.Column("diagnosis", sa.String(length=2000), nullable=True),
        sa.Column("action_taken", sa.String(length=2000), nullable=True),
        sa.Column("outcome", sa.String(length=2000), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("follow_up_due_on", sa.Date(), nullable=True),
        sa.Column("cost_minor_units", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("status_before_downtime", sa.String(length=20), nullable=True),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["assets.id"], name="fk_maintenance_records_asset_id_assets"
        ),
        sa.CheckConstraint(
            "type IN ('inspection','preventive','repair')",
            name="ck_maintenance_records_type",
        ),
        sa.CheckConstraint(
            "status IN ('open','in_progress','completed','cancelled')",
            name="ck_maintenance_records_status",
        ),
        sa.CheckConstraint(
            "cost_minor_units IS NULL OR cost_minor_units >= 0",
            name="ck_maintenance_records_cost_nonneg",
        ),
        sa.CheckConstraint(
            "completed_at IS NULL OR completed_at >= opened_at",
            name="ck_maintenance_records_completed_not_before_opened",
        ),
        sa.CheckConstraint(
            "currency IS NULL OR length(currency) = 3",
            name="ck_maintenance_records_currency_length",
        ),
        sa.CheckConstraint(
            "status_before_downtime IS NULL OR status_before_downtime IN "
            "('available','in_use','under_maintenance','retired')",
            name="ck_maintenance_records_status_before_downtime",
        ),
    )
    op.create_index("ix_maintenance_records_asset_id", "maintenance_records", ["asset_id"])
    op.create_index("ix_maintenance_records_status", "maintenance_records", ["status"])
    op.create_index("ix_maintenance_records_type", "maintenance_records", ["type"])
    op.create_index("ix_maintenance_records_opened_at", "maintenance_records", ["opened_at"])
    # Business rule in the database: at most ONE active (open/in_progress)
    # maintenance record per asset. Completed/cancelled records do not count.
    op.create_index(
        "ux_maintenance_one_active_per_asset",
        "maintenance_records",
        ["asset_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('open','in_progress')"),
    )

    op.create_table(
        "asset_status_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("previous_status", sa.String(length=20), nullable=False),
        sa.Column("new_status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["assets.id"], name="fk_asset_status_history_asset_id_assets"
        ),
        sa.CheckConstraint(
            "previous_status IN ('available','in_use','under_maintenance','retired')",
            name="ck_status_history_previous",
        ),
        sa.CheckConstraint(
            "new_status IN ('available','in_use','under_maintenance','retired')",
            name="ck_status_history_new",
        ),
    )
    op.create_index("ix_asset_status_history_asset_id", "asset_status_history", ["asset_id"])
    op.create_index("ix_asset_status_history_changed_at", "asset_status_history", ["changed_at"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("before", sa.Text(), nullable=True),
        sa.Column("after", sa.Text(), nullable=True),
        sa.Column("actor_label", sa.String(length=120), nullable=False),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_audit_events_entity", "audit_events", ["entity_type", "entity_id"])
    op.create_index("ix_audit_events_occurred_at", "audit_events", ["occurred_at"])
    op.create_index("ix_audit_events_action", "audit_events", ["action"])

    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("endpoint", sa.String(length=120), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("key", "endpoint", name="uq_idempotency_keys_key_endpoint"),
    )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.drop_index("ix_audit_events_action", table_name="audit_events")
    op.drop_index("ix_audit_events_occurred_at", table_name="audit_events")
    op.drop_index("ix_audit_events_entity", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_asset_status_history_changed_at", table_name="asset_status_history")
    op.drop_index("ix_asset_status_history_asset_id", table_name="asset_status_history")
    op.drop_table("asset_status_history")
    op.drop_index("ux_maintenance_one_active_per_asset", table_name="maintenance_records")
    op.drop_index("ix_maintenance_records_opened_at", table_name="maintenance_records")
    op.drop_index("ix_maintenance_records_type", table_name="maintenance_records")
    op.drop_index("ix_maintenance_records_status", table_name="maintenance_records")
    op.drop_index("ix_maintenance_records_asset_id", table_name="maintenance_records")
    op.drop_table("maintenance_records")
    op.drop_index("ix_assignment_history_changed_at", table_name="assignment_history")
    op.drop_index("ix_assignment_history_asset_id", table_name="assignment_history")
    op.drop_table("assignment_history")
