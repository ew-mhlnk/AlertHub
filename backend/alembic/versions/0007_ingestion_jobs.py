"""Приём данных и отложенные задачи: processed_messages, dlq_messages, scheduled_jobs (ТЗ 6.2; AGENTS 3, п. 5; D-5).

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from alert_hub.adapters.db.migration_columns import created_at, json_object, one_of, utc_time, uuid_pk
from alert_hub.adapters.db.migration_sql import allow_insert_select_only, create_monthly_partitions, run_statements

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_KINDS = (
    "escalation",
    "send_notification",
    "send_webhook",
    "gap_recovery",
    "reconcile",
    "documents_daily_check",
    "maintenance_expiry",
    "retention",
)


def upgrade() -> None:
    _create_processed_messages()
    _create_dlq_messages()
    _create_scheduled_jobs()
    _create_scheduled_jobs_indexes()


def _create_processed_messages() -> None:
    # Партиция выбирается по времени из самого сообщения (recorded_at / occurred_at): у всех копий одного
    # message_id оно одинаково, поэтому дубль попадает в ту же партицию и упирается в первичный ключ (NFR-2).
    op.create_table(
        "processed_messages",
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        utc_time("message_time"),
        sa.Column("source", sa.Text(), nullable=False),
        created_at("processed_at"),
        one_of("source", ("pft", "tms", "api"), "ck_processed_messages_source"),
        sa.PrimaryKeyConstraint("message_id", "message_time", name="pk_processed_messages"),
        postgresql_partition_by="RANGE (message_time)",
    )
    run_statements(create_monthly_partitions("processed_messages", months_ahead=2))
    run_statements(allow_insert_select_only("processed_messages"))


def _create_dlq_messages() -> None:
    op.create_table(
        "dlq_messages",
        uuid_pk(),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("routing_key", sa.Text(), nullable=False),
        sa.Column("message_id", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("body", sa.LargeBinary(), nullable=False, comment="Сырое тело как пришло"),
        created_at("received_at"),
        sa.Column("status", sa.Text(), nullable=False, server_default="new"),
        utc_time("resolved_at", nullable=True),
        sa.Column("resolved_by", sa.Text(), nullable=True),
        one_of("status", ("new", "replayed", "discarded"), "ck_dlq_messages_status"),
    )
    op.create_index("ix_dlq_messages_status_received", "dlq_messages", ["status", "received_at"])


def _create_scheduled_jobs() -> None:
    # Все таймеры и отложенные задачи — здесь, а не в памяти процесса (NFR-4, NFR-5).
    op.create_table(
        "scheduled_jobs",
        uuid_pk(),
        sa.Column("kind", sa.Text(), nullable=False),
        utc_time("run_at"),
        json_object("arguments"),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("dedup_key", sa.Text(), nullable=True),
        sa.Column("locked_by", sa.Text(), nullable=True),
        utc_time("locked_until", nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        created_at(),
        created_at("updated_at"),
        one_of("kind", JOB_KINDS, "ck_scheduled_jobs_kind"),
        one_of("status", ("pending", "running", "done", "failed", "cancelled"), "ck_scheduled_jobs_status"),
    )


def _create_scheduled_jobs_indexes() -> None:
    # Выборка воркером: SELECT ... WHERE status = 'pending' AND run_at <= now() FOR UPDATE SKIP LOCKED.
    op.create_index(
        "ix_scheduled_jobs_due", "scheduled_jobs", ["run_at"], postgresql_where=sa.text("status = 'pending'")
    )
    # Одна активная задача на ключ: эскалация одного назначения не ставится дважды (NFR-4).
    op.create_index(
        "uq_scheduled_jobs_active_dedup_key",
        "scheduled_jobs",
        ["dedup_key"],
        unique=True,
        postgresql_where=sa.text("dedup_key IS NOT NULL AND status IN ('pending', 'running')"),
    )


def downgrade() -> None:
    for table in ("scheduled_jobs", "dlq_messages", "processed_messages"):
        op.drop_table(table)
