"""Этап 5: контроль молчания — схема (FR-7…FR-10, FR-15, FR-16; AGENTS 4, пп. 12, 25).

- pft_link — состояние связи с PFT: последний heartbeat, начало наблюдения и пауза после восстановления (п. 25).
- units.monitoring_since — с какого момента трекер под контролем молчания: добавлен в реестр или вышел
  из режима обслуживания. Трекер, который ни разу не присылал данные, молчит с этого момента (ТЗ 9, этап 5).
- liveness_thresholds.subject — пороги молчания трекера (FR-8) и датчика (FR-9) в одном справочнике.
- liveness_levels — до какой ступени лестницы порогов уже дошёл алерт молчания (10.1: 30 мин → диспетчер,
  2 ч → менеджер): повторная проверка ступень не дублирует.
- scheduled_jobs.kind = liveness_check — периодическая проверка (AGENTS 3, п. 5).

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from alert_hub.adapters.db.migration_columns import created_at, one_of, utc_time

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_JOB_KINDS = (
    "escalation",
    "send_notification",
    "send_webhook",
    "gap_recovery",
    "reconcile",
    "documents_daily_check",
    "maintenance_expiry",
    "retention",
    "last_seen_flush",
)
NEW_JOB_KINDS = (*OLD_JOB_KINDS, "liveness_check")


def _kinds_check(kinds: Sequence[str]) -> str:
    quoted = ", ".join(f"'{kind}'" for kind in kinds)
    return f"kind IN ({quoted})"


def upgrade() -> None:
    op.drop_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", type_="check")
    op.create_check_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", _kinds_check(NEW_JOB_KINDS))
    _create_pft_link()
    op.add_column("units", utc_time("monitoring_since", nullable=True))
    op.execute("UPDATE units SET monitoring_since = created_at")
    op.alter_column("units", "monitoring_since", nullable=False, server_default=sa.text("now()"))
    _extend_thresholds()
    _create_liveness_levels()
    # Проверка молчания раз в минуту читает последний алерт FR-8/FR-9/FR-10 по каждому трекеру и датчику.
    op.create_index(
        "ix_alerts_type_unit_triggered",
        "alerts",
        ["type_code", "unit_id", "sensor", "triggered_at"],
        postgresql_where=sa.text("unit_id IS NOT NULL"),
    )


def _create_pft_link() -> None:
    op.create_table(
        "pft_link",
        sa.Column("source", sa.Text(), primary_key=True, comment="Интеграция; сейчас одна — pft"),
        utc_time("last_heartbeat_at", nullable=True),
        utc_time("watch_started_at"),
        utc_time("silence_grace_until", nullable=True),
        created_at("updated_at"),
    )
    op.execute("INSERT INTO pft_link (source, watch_started_at) VALUES ('pft', now())")


def _extend_thresholds() -> None:
    op.add_column(
        "liveness_thresholds",
        sa.Column("subject", sa.Text(), nullable=False, server_default="tracker", comment="tracker (FR-8) | sensor"),
    )
    op.create_check_constraint("ck_liveness_thresholds_subject", "liveness_thresholds",
                               "subject IN ('tracker', 'sensor')")  # fmt: skip
    op.drop_constraint("uq_liveness_thresholds_context_level", "liveness_thresholds", type_="unique")
    op.create_unique_constraint(
        "uq_liveness_thresholds_subject_context_level", "liveness_thresholds", ["subject", "context", "level"]
    )


def _create_liveness_levels() -> None:
    op.create_table(
        "liveness_levels",
        sa.Column("alert_id", sa.Uuid(), sa.ForeignKey("alerts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("context", sa.Text(), nullable=False),
        created_at("updated_at"),
        one_of("context", ("in_trip", "off_trip"), "ck_liveness_levels_context"),
    )


def downgrade() -> None:
    op.drop_index("ix_alerts_type_unit_triggered", table_name="alerts")
    op.drop_table("liveness_levels")
    op.drop_constraint("uq_liveness_thresholds_subject_context_level", "liveness_thresholds", type_="unique")
    op.execute("DELETE FROM liveness_thresholds WHERE subject <> 'tracker'")
    op.create_unique_constraint("uq_liveness_thresholds_context_level", "liveness_thresholds", ["context", "level"])
    op.drop_constraint("ck_liveness_thresholds_subject", "liveness_thresholds", type_="check")
    op.drop_column("liveness_thresholds", "subject")
    op.drop_column("units", "monitoring_since")
    op.drop_table("pft_link")
    op.execute("DELETE FROM scheduled_jobs WHERE kind = 'liveness_check'")
    op.drop_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", type_="check")
    op.create_check_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", _kinds_check(OLD_JOB_KINDS))
