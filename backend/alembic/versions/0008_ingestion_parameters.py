"""Этап 1: параметры приёма данных PFT и задача сброса LastSeen (AGENTS 4, пп. 18, 19, 25; ТЗ 5.4, FR-11).

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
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
)
NEW_JOB_KINDS = (*OLD_JOB_KINDS, "last_seen_flush")

# Значения по умолчанию; меняются правкой справочника, без деплоя (FR-11).
PARAMETERS: tuple[tuple[str, int, str], ...] = (
    ("clock_future_tolerance_sec", 300, "На сколько секунд recorded_at может опережать received_at (AGENTS 4, п. 18)"),
    ("pft_history_limit_sec", 7 * 24 * 3600, "Сколько PFT хранит телеметрию; более старое recorded_at неверно (5.1)"),
    ("seq_reset_tolerance_sec", 300, "Меньший seq с recorded_at новее на столько секунд — сброс счётчика (п. 19)"),
    ("reconcile_units_state_interval_sec", 300, "Период сверки seq с GET /units/state (5.4: каждые 5 минут)"),
    ("reconcile_units_registry_interval_sec", 3600, "Период синхронизации реестра GET /units (5.4: раз в час)"),
)


def _kinds_check(kinds: Sequence[str]) -> str:
    quoted = ", ".join(f"'{kind}'" for kind in kinds)
    return f"kind IN ({quoted})"


def upgrade() -> None:
    op.drop_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", type_="check")
    op.create_check_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", _kinds_check(NEW_JOB_KINDS))
    insert = sa.text(
        "INSERT INTO parameters (key, value, description) VALUES (:key, CAST(:value AS jsonb), :description) "
        "ON CONFLICT (key) DO NOTHING"
    )
    for key, value, description in PARAMETERS:
        op.execute(insert.bindparams(key=key, value=json.dumps(value), description=description))


def downgrade() -> None:
    delete = sa.text("DELETE FROM parameters WHERE key = :key")
    for key, _value, _description in PARAMETERS:
        op.execute(delete.bindparams(key=key))
    op.execute("DELETE FROM scheduled_jobs WHERE kind = 'last_seen_flush'")
    op.drop_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", type_="check")
    op.create_check_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", _kinds_check(OLD_JOB_KINDS))
