"""Алерты, получатели, журнал, доказательства, доставки и ссылки реакции (ТЗ 6.1, 6.2; AGENTS 4, пп. 1, 5, 16, 31).

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from alert_hub.adapters.db.migration_columns import (
    created_at,
    foreign_uuid,
    json_object,
    one_of,
    utc_time,
    uuid_column,
    uuid_pk,
)
from alert_hub.adapters.db.migration_sql import create_monthly_partitions, make_append_only, run_statements

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALERT_STATUSES = ("created", "notified", "acknowledged", "escalated", "resolved", "auto_resolved")
ASSIGNMENT_STATUSES = ("pending", "timed_out", "acknowledged", "in_progress", "resolved", "reassigned", "rejected")
ACTOR_TYPES = ("system", "api_client", "user")


def upgrade() -> None:
    _create_alerts()
    _create_alert_indexes()
    _create_alert_assignments()
    _create_alert_timeline()
    _create_alert_evidence()
    _create_deliveries()
    _create_reaction_links()


def _create_alerts() -> None:
    op.create_table(
        "alerts",
        uuid_pk(),
        sa.Column("type_code", sa.Text(), sa.ForeignKey("alert_types.code"), nullable=False),
        foreign_uuid("trip_id", "trips.id", nullable=True),
        sa.Column("unit_id", sa.Text(), sa.ForeignKey("units.unit_id"), nullable=True),
        sa.Column("compartment", sa.SmallInteger(), nullable=True),
        sa.Column("sensor", sa.Text(), nullable=True),
        sa.Column("dedup_key", sa.Text(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, comment="Кэш вычисленного статуса (AGENTS 3, п. 7)"),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("late", sa.Boolean(), nullable=False, server_default=sa.false()),
        utc_time("triggered_at"),
        utc_time("resolved_at", nullable=True),
        json_object("criteria_snapshot"),
        sa.Column("directory_revision", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        created_at(),
        one_of("status", ALERT_STATUSES, "ck_alerts_status"),
        one_of("severity", ("low", "medium", "high", "critical"), "ck_alerts_severity"),
        sa.CheckConstraint(
            "resolution IS NULL OR resolution IN ('policy', 'auto', 'manual')", name="ck_alerts_resolution"
        ),
        sa.CheckConstraint("compartment IS NULL OR compartment BETWEEN 1 AND 3", name="ck_alerts_compartment"),
    )


def _create_alert_indexes() -> None:
    # Один открытый алерт на ключ дедупликации (FR-14, FR-17; AGENTS 4, п. 1).
    op.create_index(
        "uq_alerts_open_dedup_key",
        "alerts",
        ["dedup_key"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('resolved', 'auto_resolved')"),
    )
    op.create_index("ix_alerts_status_triggered_at", "alerts", ["status", "triggered_at"])
    op.create_index("ix_alerts_trip_id", "alerts", ["trip_id"])
    op.create_index("ix_alerts_unit_id", "alerts", ["unit_id"])


def _create_alert_assignments() -> None:
    op.create_table(
        "alert_assignments",
        uuid_pk(),
        foreign_uuid("alert_id", "alerts.id", ondelete="CASCADE"),
        foreign_uuid("employee_id", "employees.id"),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        utc_time("sla_deadline"),
        utc_time("reacted_at", nullable=True),
        sa.Column("reacted_via", sa.Text(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        foreign_uuid("reassigned_from_id", "alert_assignments.id", nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        created_at(),
        one_of("status", ASSIGNMENT_STATUSES, "ck_alert_assignments_status"),
        sa.CheckConstraint("level >= 0", name="ck_alert_assignments_level"),
    )
    op.create_index("ix_alert_assignments_alert_id", "alert_assignments", ["alert_id"])
    op.create_index("ix_alert_assignments_employee_status", "alert_assignments", ["employee_id", "status"])


def _create_alert_timeline() -> None:
    op.create_table(
        "alert_timeline",
        uuid_column("id"),
        foreign_uuid("alert_id", "alerts.id"),
        sa.Column("event", sa.Text(), nullable=False),
        json_object("payload"),
        sa.Column("actor_type", sa.Text(), nullable=False, server_default="system"),
        sa.Column("actor_id", sa.Text(), nullable=True),
        created_at("recorded_at"),
        one_of("actor_type", ACTOR_TYPES, "ck_alert_timeline_actor_type"),
        sa.PrimaryKeyConstraint("id", "recorded_at", name="pk_alert_timeline"),
        postgresql_partition_by="RANGE (recorded_at)",
    )
    op.create_index("ix_alert_timeline_alert_recorded", "alert_timeline", ["alert_id", "recorded_at"])
    run_statements(create_monthly_partitions("alert_timeline", months_ahead=2))
    run_statements(make_append_only("alert_timeline"))


def _create_alert_evidence() -> None:
    # Показания, на которых сработало правило: PFT хранит телеметрию 7 дней, а разбор претензий дольше (п. 16).
    op.create_table(
        "alert_evidence",
        uuid_column("id"),
        foreign_uuid("alert_id", "alerts.id"),
        utc_time("recorded_at"),
        utc_time("received_at"),
        sa.Column("compartment", sa.SmallInteger(), nullable=True),
        sa.Column("sensor", sa.Text(), nullable=False),
        sa.Column("numeric_value", sa.Numeric(), nullable=True),
        sa.Column("state_value", sa.Text(), nullable=True),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        created_at("captured_at"),
        sa.PrimaryKeyConstraint("id", "captured_at", name="pk_alert_evidence"),
        postgresql_partition_by="RANGE (captured_at)",
    )
    op.create_index("ix_alert_evidence_alert_recorded", "alert_evidence", ["alert_id", "recorded_at"])
    run_statements(create_monthly_partitions("alert_evidence", months_ahead=2))
    run_statements(make_append_only("alert_evidence"))


def _create_deliveries() -> None:
    # Каждая попытка — новая строка (FR-52). Адрес маскирован, текст сообщения не хранится (AGENTS 4, п. 23).
    op.create_table(
        "deliveries",
        uuid_column("id"),
        foreign_uuid("assignment_id", "alert_assignments.id", nullable=True),
        foreign_uuid("webhook_subscription_id", "webhook_subscriptions.id", nullable=True),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("attempt", sa.SmallInteger(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("address_masked", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        utc_time("sent_at", nullable=True),
        created_at(),
        one_of("channel", ("mail", "viber", "telegram", "truckoffice", "webhook"), "ck_deliveries_channel"),
        one_of("status", ("delivered", "temporary_failure", "permanent_failure"), "ck_deliveries_status"),
        sa.CheckConstraint(
            "(assignment_id IS NOT NULL) <> (webhook_subscription_id IS NOT NULL)", name="ck_deliveries_target"
        ),
        sa.PrimaryKeyConstraint("id", "created_at", name="pk_deliveries"),
        postgresql_partition_by="RANGE (created_at)",
    )
    op.create_index("ix_deliveries_assignment_id", "deliveries", ["assignment_id"])
    run_statements(create_monthly_partitions("deliveries", months_ahead=2))
    run_statements(make_append_only("deliveries"))


def _create_reaction_links() -> None:
    op.create_table(
        "reaction_links",
        sa.Column("token_hash", sa.Text(), primary_key=True, comment="HMAC-SHA256 токена; сам токен не хранится"),
        foreign_uuid("assignment_id", "alert_assignments.id", ondelete="CASCADE"),
        utc_time("expires_at"),
        utc_time("used_at", nullable=True),
        created_at(),
    )
    op.create_index("ix_reaction_links_assignment_id", "reaction_links", ["assignment_id"])


def downgrade() -> None:
    for table in (
        "reaction_links",
        "deliveries",
        "alert_evidence",
        "alert_timeline",
        "alert_assignments",
        "alerts",
    ):
        op.drop_table(table)
