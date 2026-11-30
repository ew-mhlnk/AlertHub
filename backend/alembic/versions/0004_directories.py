"""Справочники и их история изменений (ТЗ 6.1, 6.2, FR-11; AGENTS 4, пп. 1, 7, 11, 22, 23; D-5).

Revision ID: 0004
Revises: 0003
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
    text_array,
    utc_time,
    uuid_column,
    uuid_pk,
)
from alert_hub.adapters.db.migration_sql import create_monthly_partitions, make_append_only, run_statements

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEVERITIES = ("low", "medium", "high", "critical")
ROLES = ("driver", "manager", "dispatcher", "security", "tech", "admin")
CHANNELS = ("mail", "viber", "telegram", "truckoffice", "webhook")


def upgrade() -> None:
    _create_alert_types()
    _create_recipient_rules()
    _create_notification_templates()
    _create_liveness_thresholds()
    _create_role_assignments()
    _create_parameters_and_retention()
    _create_directory_history()


def _create_alert_types() -> None:
    op.create_table(
        "alert_types",
        sa.Column("code", sa.Text(), primary_key=True, comment="FR-1 … FR-10, TECH-*"),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("default_severity", sa.Text(), nullable=False),
        sa.Column("trigger_delay_sec", sa.Integer(), nullable=False),
        sa.Column("auto_resolve_window_sec", sa.Integer(), nullable=False),
        sa.Column("closing_policy", sa.Text(), nullable=False),
        sa.Column("auto_resolvable", sa.Boolean(), nullable=False),
        sa.Column("late_policy", sa.Text(), nullable=False, server_default="escalate_normally"),
        sa.Column("dedup_template", sa.Text(), nullable=False),
        sa.Column("evidence_before_sec", sa.Integer(), nullable=False, server_default="0"),
        json_object("rule_settings"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        one_of("default_severity", SEVERITIES, "ck_alert_types_severity"),
        one_of("closing_policy", ("all_required", "any"), "ck_alert_types_closing_policy"),
        one_of(
            "late_policy",
            ("escalate_normally", "notify_without_escalation", "auto_resolve_with_report"),
            "ck_alert_types_late_policy",
        ),
        sa.CheckConstraint(
            "trigger_delay_sec >= 0 AND auto_resolve_window_sec >= 0 AND evidence_before_sec >= 0",
            name="ck_alert_types_non_negative",
        ),
    )


def _create_recipient_rules() -> None:
    op.create_table(
        "recipient_rules",
        uuid_pk(),
        sa.Column("alert_type_code", sa.Text(), sa.ForeignKey("alert_types.code"), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("sla_sec", sa.Integer(), nullable=False),
        sa.Column("reaction_required", sa.Boolean(), nullable=False),
        text_array("channels"),
        sa.Column("fallback_channel", sa.Text(), nullable=True),
        one_of("role", ROLES, "ck_recipient_rules_role"),
        sa.CheckConstraint("level >= 0 AND sla_sec >= 0", name="ck_recipient_rules_non_negative"),
        sa.CheckConstraint(f"channels <@ ARRAY{list(CHANNELS)}::text[]", name="ck_recipient_rules_channels"),
        sa.UniqueConstraint("alert_type_code", "level", "role", name="uq_recipient_rules_type_level_role"),
    )


def _create_notification_templates() -> None:
    op.create_table(
        "notification_templates",
        uuid_pk(),
        sa.Column("alert_type_code", sa.Text(), sa.ForeignKey("alert_types.code"), nullable=True),
        sa.Column("purpose", sa.Text(), nullable=False, server_default="alert"),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("locale", sa.Text(), nullable=False, server_default="ru"),
        sa.Column("subject", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        one_of("channel", CHANNELS, "ck_notification_templates_channel"),
        one_of("purpose", ("alert", "silent_resolve", "digest"), "ck_notification_templates_purpose"),
        sa.UniqueConstraint(
            "alert_type_code",
            "purpose",
            "channel",
            "locale",
            name="uq_notification_templates_key",
            postgresql_nulls_not_distinct=True,
        ),
    )


def _create_liveness_thresholds() -> None:
    # ТЗ 10.1: в рейсе 30 мин → диспетчер, 2 ч → менеджер; вне рейса 1 день → диспетчер, 3 дня → техслужба.
    op.create_table(
        "liveness_thresholds",
        uuid_pk(),
        sa.Column("context", sa.Text(), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("silence_sec", sa.Integer(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        one_of("context", ("in_trip", "off_trip"), "ck_liveness_thresholds_context"),
        one_of("role", ROLES, "ck_liveness_thresholds_role"),
        sa.CheckConstraint("silence_sec > 0", name="ck_liveness_thresholds_positive"),
        sa.UniqueConstraint("context", "level", name="uq_liveness_thresholds_context_level"),
    )


def _create_role_assignments() -> None:
    op.create_table(
        "role_assignments",
        uuid_pk(),
        sa.Column("role", sa.Text(), nullable=False),
        foreign_uuid("employee_id", "employees.id"),
        sa.Column("branch", sa.Text(), nullable=True, comment="Необязательный фильтр по филиалу"),
        sa.Column("duty_schedule", postgresql.JSONB(), nullable=True, comment="Необязательный график дежурств"),
        utc_time("valid_from", nullable=True),
        utc_time("valid_to", nullable=True),
        one_of("role", ("dispatcher", "security", "tech", "admin"), "ck_role_assignments_role"),
    )
    op.create_index("ix_role_assignments_role", "role_assignments", ["role"])


def _create_parameters_and_retention() -> None:
    op.create_table(
        "parameters",
        sa.Column("key", sa.Text(), primary_key=True, comment="Например clock_future_tolerance_sec"),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
    )
    op.create_table(
        "retention_policies",
        sa.Column("data_kind", sa.Text(), primary_key=True, comment="alerts, deliveries, audit_log, ..."),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.CheckConstraint("retention_days > 0", name="ck_retention_policies_positive"),
    )


def _create_directory_history() -> None:
    # Текущая ревизия каждого справочника: PUT с If-Match сравнивает её под блокировкой строки (AGENTS 4, п. 22).
    op.create_table(
        "directory_heads",
        sa.Column("directory", sa.Text(), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"),
        utc_time("changed_at", nullable=True),
    )
    op.create_table(
        "directory_revisions",
        uuid_column("id"),
        sa.Column("directory", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Text(), nullable=False),
        created_at("changed_at"),
        sa.Column("reason", sa.Text(), nullable=False),
        json_object("before"),
        json_object("after"),
        one_of("actor_type", ("api_client", "user"), "ck_directory_revisions_actor_type"),
        sa.PrimaryKeyConstraint("id", "changed_at", name="pk_directory_revisions"),
        postgresql_partition_by="RANGE (changed_at)",
    )
    op.create_index("ix_directory_revisions_directory", "directory_revisions", ["directory", "revision"])
    run_statements(create_monthly_partitions("directory_revisions", months_ahead=2))
    run_statements(make_append_only("directory_revisions"))


def downgrade() -> None:
    for table in (
        "directory_revisions",
        "directory_heads",
        "retention_policies",
        "parameters",
        "role_assignments",
        "liveness_thresholds",
        "notification_templates",
        "recipient_rules",
        "alert_types",
    ):
        op.drop_table(table)
