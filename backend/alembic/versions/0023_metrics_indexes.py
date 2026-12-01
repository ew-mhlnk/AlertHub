"""Индексы для метрик /metrics (NFR-8; AGENTS 4, п. 32): каждый опрос Prometheus читает только свежие строки.

- telemetry_readings.stored_at — задержка обработки и возраст последнего показания за 5 минут;
- alert_assignments.reacted_at — время до реакции за сутки;
- scheduled_jobs: дозапросы пропусков за сутки и проваленные задачи.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_telemetry_readings_stored_at", "telemetry_readings", ["stored_at"])
    op.create_index("ix_alert_assignments_reacted_at", "alert_assignments", ["reacted_at"],
                    postgresql_where=sa.text("reacted_at IS NOT NULL"))  # fmt: skip
    op.create_index("ix_scheduled_jobs_gap_recovery_created", "scheduled_jobs", ["created_at"],
                    postgresql_where=sa.text("kind = 'gap_recovery'"))  # fmt: skip
    op.create_index("ix_scheduled_jobs_failed_kind", "scheduled_jobs", ["kind"],
                    postgresql_where=sa.text("status = 'failed'"))  # fmt: skip


def downgrade() -> None:
    for name, table in (
        ("ix_scheduled_jobs_failed_kind", "scheduled_jobs"),
        ("ix_scheduled_jobs_gap_recovery_created", "scheduled_jobs"),
        ("ix_alert_assignments_reacted_at", "alert_assignments"),
        ("ix_telemetry_readings_stored_at", "telemetry_readings"),
    ):
        op.drop_index(name, table_name=table)
