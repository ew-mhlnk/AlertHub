"""Клиенты API, подписки webhooks, ключи идемпотентности и журнал действий (ТЗ 6.1, 7.2; D-3; AGENTS 4, пп. 21–25).

Revision ID: 0005
Revises: 0004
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
    text_array,
    utc_time,
    uuid_column,
    uuid_pk,
)
from alert_hub.adapters.db.migration_sql import create_monthly_partitions, make_append_only, run_statements

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _create_api_clients()
    _create_webhook_subscriptions()
    _create_idempotency_keys()
    _create_audit_log()


def _create_api_clients() -> None:
    op.create_table(
        "api_clients",
        uuid_pk(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("key_hash", sa.Text(), nullable=False, comment="HMAC-SHA256 ключа; сам ключ не хранится"),
        text_array("scopes"),
        sa.Column("identity_system", sa.Text(), nullable=True, comment="От имени чьих сотрудников действует клиент"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        created_at(),
        sa.CheckConstraint(
            "identity_system IS NULL OR identity_system IN ('tms', 'truckoffice', 'telegram', 'viber', 'email')",
            name="ck_api_clients_identity_system",
        ),
        sa.UniqueConstraint("key_hash", name="uq_api_clients_key_hash"),
    )


def _create_webhook_subscriptions() -> None:
    # Секрет подписи хранится зашифрованным, а не хэшем: HMAC считается только по исходному секрету (D-3).
    op.create_table(
        "webhook_subscriptions",
        uuid_pk(),
        foreign_uuid("api_client_id", "api_clients.id"),
        sa.Column("url", sa.Text(), nullable=False),
        text_array("events"),
        sa.Column("secret_encrypted", sa.LargeBinary(), nullable=False, comment="AES-GCM"),
        sa.Column("secret_key_version", sa.Integer(), nullable=False, comment="Версия ключа шифрования для ротации"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        created_at(),
        sa.CheckConstraint("url LIKE 'https://%'", name="ck_webhook_subscriptions_https"),
    )
    op.create_index("ix_webhook_subscriptions_api_client_id", "webhook_subscriptions", ["api_client_id"])


def _create_idempotency_keys() -> None:
    # В PostgreSQL, а не в Redis: потеря Redis не должна приводить к дублям (AGENTS 4, п. 25).
    op.create_table(
        "idempotency_keys",
        sa.Column("client_id", sa.Text(), primary_key=True),
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("response_status", sa.SmallInteger(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(), nullable=True),
        created_at(),
        utc_time("expires_at"),
    )
    op.create_index("ix_idempotency_keys_expires_at", "idempotency_keys", ["expires_at"])


def _create_audit_log() -> None:
    op.create_table(
        "audit_log",
        uuid_column("id"),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Text(), nullable=False),
        sa.Column(
            "action", sa.Text(), nullable=False, comment="maintenance.set, alert.closed_manually, dlq.replay, ..."
        ),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        json_object("details"),
        created_at("occurred_at"),
        sa.CheckConstraint("actor_type IN ('system', 'api_client', 'user')", name="ck_audit_log_actor_type"),
        sa.PrimaryKeyConstraint("id", "occurred_at", name="pk_audit_log"),
        postgresql_partition_by="RANGE (occurred_at)",
    )
    op.create_index("ix_audit_log_target", "audit_log", ["target_type", "target_id"])
    run_statements(create_monthly_partitions("audit_log", months_ahead=2))
    run_statements(make_append_only("audit_log"))


def downgrade() -> None:
    for table in ("audit_log", "idempotency_keys", "webhook_subscriptions", "api_clients"):
        op.drop_table(table)
