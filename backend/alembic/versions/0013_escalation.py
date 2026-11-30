"""Этап 4: эскалация по получателю (FR-40…FR-44; NFR-4, NFR-5; AGENTS 4, пп. 5, 7, 11).

- alert_assignments.escalated_at — по получателю уже подключён следующий уровень: повторный таймер или вторая
  реплика уровень не дублируют (NFR-4).
- alert_types.notify_all_levels — все уровни матрицы получают алерт сразу (FR-42: FR-3 и FR-4).
- notification_templates: тихое письмо об авто-закрытии на email (FR-44; late_policy auto_resolve_with_report).

Сами таймеры — строки scheduled_jobs (kind = escalation), таблица заведена на этапе 0 (AGENTS 3, п. 5).

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from alert_hub.adapters.db.migration_columns import utc_time

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALL_LEVELS_TYPES = ("FR-3", "FR-4")
SILENT_SUBJECT = "Alert Hub: закрыт автоматически — {alert_title}"
SILENT_BODY = (
    "Алерт закрыт автоматически, отвечать не нужно.\n{alert_title}\nКритичность: {severity}\nРейс: {tms_trip_id}\n"
    "Трекер: {unit_id}, камера {compartment}\nВремя срабатывания: {triggered_at}\n{late_note}"
)


def upgrade() -> None:
    op.add_column(
        "alert_assignments",
        utc_time("escalated_at", nullable=True),
    )
    op.add_column(
        "alert_types",
        sa.Column("notify_all_levels", sa.Boolean(), nullable=False, server_default=sa.false(),
                  comment="Все уровни матрицы уведомляются сразу (FR-42)"),
    )  # fmt: skip
    update = sa.text("UPDATE alert_types SET notify_all_levels = true WHERE code = :code")
    for code in ALL_LEVELS_TYPES:
        op.execute(update.bindparams(code=code))
    insert = sa.text(
        "INSERT INTO notification_templates (alert_type_code, purpose, channel, locale, subject, body) "
        "VALUES (NULL, 'silent_resolve', 'mail', 'ru', :subject, :body) ON CONFLICT ON CONSTRAINT "
        "uq_notification_templates_key DO NOTHING"
    )
    op.execute(insert.bindparams(subject=SILENT_SUBJECT, body=SILENT_BODY))


def downgrade() -> None:
    op.execute(
        "DELETE FROM notification_templates WHERE alert_type_code IS NULL AND purpose = 'silent_resolve' "
        "AND channel = 'mail'"
    )
    op.drop_column("alert_types", "notify_all_levels")
    op.drop_column("alert_assignments", "escalated_at")
