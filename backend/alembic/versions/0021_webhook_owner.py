"""Подписку webhooks может создать и пользователь консоли, не только клиент API (ТЗ 7.2; AGENTS 4, п. 21).

api_client_id становится необязательным, а created_by хранит автора (тип:id, как actor в AuditLog).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("webhook_subscriptions", "api_client_id", nullable=True)
    op.add_column("webhook_subscriptions", sa.Column("created_by", sa.Text(), nullable=False, server_default="system"))
    op.create_index("ix_webhook_subscriptions_events", "webhook_subscriptions", ["events"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_webhook_subscriptions_events", table_name="webhook_subscriptions")
    op.drop_column("webhook_subscriptions", "created_by")
    op.execute("DELETE FROM webhook_subscriptions WHERE api_client_id IS NULL")
    op.alter_column("webhook_subscriptions", "api_client_id", nullable=False)
