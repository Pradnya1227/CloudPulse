"""initial schema and default alert thresholds

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-07 13:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "machines",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("machine_identifier", sa.String(length=128), nullable=True),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("os_name", sa.String(length=64), nullable=True),
        sa.Column("os_version", sa.String(length=128), nullable=True),
        sa.Column("architecture", sa.String(length=32), nullable=True),
        sa.Column("agent_token_hash", sa.String(length=64), nullable=False),
        sa.Column("agent_token_prefix", sa.String(length=16), nullable=False),
        sa.Column("heartbeat_timeout_seconds", sa.Integer(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "registered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "heartbeat_timeout_seconds IS NULL OR heartbeat_timeout_seconds > 0",
            name="ck_machines_heartbeat_timeout_positive",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("agent_token_hash"),
        sa.UniqueConstraint("machine_identifier"),
    )
    op.create_index("ix_machines_last_seen_at", "machines", ["last_seen_at"], unique=False)

    op.create_table(
        "metrics",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("machine_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("cpu_percent", sa.Float(precision=24), nullable=False),
        sa.Column("ram_percent", sa.Float(precision=24), nullable=False),
        sa.Column("ram_total_bytes", sa.BigInteger(), nullable=False),
        sa.Column("ram_used_bytes", sa.BigInteger(), nullable=False),
        sa.Column("ram_available_bytes", sa.BigInteger(), nullable=False),
        sa.Column("disk_percent", sa.Float(precision=24), nullable=False),
        sa.Column("disk_total_bytes", sa.BigInteger(), nullable=False),
        sa.Column("disk_used_bytes", sa.BigInteger(), nullable=False),
        sa.Column("disk_available_bytes", sa.BigInteger(), nullable=False),
        sa.Column("network_bytes_sent", sa.BigInteger(), nullable=False),
        sa.Column("network_bytes_recv", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("cpu_percent >= 0 AND cpu_percent <= 100", name="ck_metrics_cpu_range"),
        sa.CheckConstraint("ram_percent >= 0 AND ram_percent <= 100", name="ck_metrics_ram_range"),
        sa.CheckConstraint(
            "disk_percent >= 0 AND disk_percent <= 100",
            name="ck_metrics_disk_range",
        ),
        sa.CheckConstraint("ram_total_bytes >= 0", name="ck_metrics_ram_total_nonneg"),
        sa.CheckConstraint("ram_used_bytes >= 0", name="ck_metrics_ram_used_nonneg"),
        sa.CheckConstraint("ram_available_bytes >= 0", name="ck_metrics_ram_available_nonneg"),
        sa.CheckConstraint("disk_total_bytes >= 0", name="ck_metrics_disk_total_nonneg"),
        sa.CheckConstraint("disk_used_bytes >= 0", name="ck_metrics_disk_used_nonneg"),
        sa.CheckConstraint("disk_available_bytes >= 0", name="ck_metrics_disk_available_nonneg"),
        sa.CheckConstraint("network_bytes_sent >= 0", name="ck_metrics_net_sent_nonneg"),
        sa.CheckConstraint("network_bytes_recv >= 0", name="ck_metrics_net_recv_nonneg"),
        sa.ForeignKeyConstraint(["machine_id"], ["machines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_metrics_machine_recorded_at",
        "metrics",
        ["machine_id", sa.text("recorded_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_metrics_recorded_at",
        "metrics",
        [sa.text("recorded_at DESC")],
        unique=False,
    )

    op.create_table(
        "alert_thresholds",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("machine_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resource_type", sa.String(length=16), nullable=False),
        sa.Column("warning_threshold", sa.Float(precision=24), nullable=True),
        sa.Column("critical_threshold", sa.Float(precision=24), nullable=False),
        sa.Column(
            "enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "resource_type IN ('cpu', 'ram', 'disk')",
            name="ck_alert_thresholds_resource_type",
        ),
        sa.CheckConstraint(
            "warning_threshold IS NULL OR (warning_threshold > 0 AND warning_threshold <= 100)",
            name="ck_alert_thresholds_warning_range",
        ),
        sa.CheckConstraint(
            "critical_threshold > 0 AND critical_threshold <= 100",
            name="ck_alert_thresholds_critical_range",
        ),
        sa.CheckConstraint(
            "warning_threshold IS NULL OR critical_threshold >= warning_threshold",
            name="ck_alert_thresholds_critical_gte_warning",
        ),
        sa.ForeignKeyConstraint(["machine_id"], ["machines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_threshold_global_resource",
        "alert_thresholds",
        ["resource_type"],
        unique=True,
        postgresql_where=sa.text("machine_id IS NULL"),
    )
    op.create_index(
        "uq_threshold_machine_resource",
        "alert_thresholds",
        ["machine_id", "resource_type"],
        unique=True,
        postgresql_where=sa.text("machine_id IS NOT NULL"),
    )

    op.create_table(
        "alerts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("machine_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("resource_type", sa.String(length=16), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("observed_value", sa.Float(precision=24), nullable=False),
        sa.Column("threshold_value", sa.Float(precision=24), nullable=False),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.String(length=32), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "resource_type IN ('cpu', 'ram', 'disk')",
            name="ck_alerts_resource_type",
        ),
        sa.CheckConstraint(
            "severity IN ('warning', 'critical')",
            name="ck_alerts_severity",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'acknowledged', 'resolved')",
            name="ck_alerts_status",
        ),
        sa.CheckConstraint(
            "resolved_by IS NULL OR resolved_by IN ('system_recovery', 'user')",
            name="ck_alerts_resolved_by",
        ),
        sa.ForeignKeyConstraint(["machine_id"], ["machines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_alerts_open_machine_resource",
        "alerts",
        ["machine_id", "resource_type"],
        unique=True,
        postgresql_where=sa.text("status IN ('active', 'acknowledged')"),
    )
    op.create_index(
        "ix_alerts_status_triggered_at",
        "alerts",
        ["status", sa.text("triggered_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_alerts_machine_triggered_at",
        "alerts",
        ["machine_id", sa.text("triggered_at DESC")],
        unique=False,
    )

    # Seed approved global default thresholds:
    # CPU: Warning 75%, Critical 90%
    # RAM: Warning 80%, Critical 90%
    # Disk: Warning 85%, Critical 95%
    alert_thresholds_table = sa.table(
        "alert_thresholds",
        sa.column("resource_type", sa.String),
        sa.column("warning_threshold", sa.Float),
        sa.column("critical_threshold", sa.Float),
        sa.column("enabled", sa.Boolean),
    )
    op.bulk_insert(
        alert_thresholds_table,
        [
            {
                "resource_type": "cpu",
                "warning_threshold": 75.0,
                "critical_threshold": 90.0,
                "enabled": True,
            },
            {
                "resource_type": "ram",
                "warning_threshold": 80.0,
                "critical_threshold": 90.0,
                "enabled": True,
            },
            {
                "resource_type": "disk",
                "warning_threshold": 85.0,
                "critical_threshold": 95.0,
                "enabled": True,
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_alerts_machine_triggered_at", table_name="alerts")
    op.drop_index("ix_alerts_status_triggered_at", table_name="alerts")
    op.drop_index("uq_alerts_open_machine_resource", table_name="alerts")
    op.drop_table("alerts")

    op.drop_index("uq_threshold_machine_resource", table_name="alert_thresholds")
    op.drop_index("uq_threshold_global_resource", table_name="alert_thresholds")
    op.drop_table("alert_thresholds")

    op.drop_index("ix_metrics_recorded_at", table_name="metrics")
    op.drop_index("ix_metrics_machine_recorded_at", table_name="metrics")
    op.drop_table("metrics")

    op.drop_index("ix_machines_last_seen_at", table_name="machines")
    op.drop_table("machines")
