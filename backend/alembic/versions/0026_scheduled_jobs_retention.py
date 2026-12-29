"""Срок хранения завершённых задач scheduled_jobs и индекс истории отправок webhooks (AGENTS 4, п. 23; FR-51, FR-52).

- retention_policies: scheduled_jobs — 30 дней (допущение, меняется в консоли). Удаляются только завершённые задачи.
- ix_scheduled_jobs_finished — по нему очистка находит старые завершённые задачи.
- ix_scheduled_jobs_webhook_deliveries — диалог отправок подписки в консоли (listWebhookDeliveries).

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RETENTION_DAYS = 30


def upgrade() -> None:
    op.execute(
        f"INSERT INTO retention_policies (data_kind, retention_days) VALUES ('scheduled_jobs', {RETENTION_DAYS}) "
        "ON CONFLICT DO NOTHING"
    )
    op.create_index("ix_scheduled_jobs_finished", "scheduled_jobs", ["updated_at"],
                    postgresql_where=sa.text("status IN ('done', 'failed', 'cancelled')"))  # fmt: skip
    op.create_index(
        "ix_scheduled_jobs_webhook_deliveries",
        "scheduled_jobs",
        [sa.text("(arguments->>'subscription_id')"), sa.text("created_at DESC"), sa.text("id DESC")],
        postgresql_where=sa.text("kind = 'send_webhook' AND arguments->>'scope' = 'webhook_delivery'"),
    )


def downgrade() -> None:
    op.drop_index("ix_scheduled_jobs_webhook_deliveries", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_finished", table_name="scheduled_jobs")
    op.execute("DELETE FROM retention_policies WHERE data_kind = 'scheduled_jobs'")
