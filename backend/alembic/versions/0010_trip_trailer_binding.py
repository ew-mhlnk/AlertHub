"""Прицеп рейса для повторного поиска трекера и тип TECH-TRIP-UNIT «рейс без трекера» (ТЗ 5.6, 5.7; AGENTS 4, пп. 1, 4).

Трекер рейса ищется по прицепу TMS. Если его ещё нет в реестре PFT, рейс ждёт: прицеп хранится в trips,
чтобы найти трекер позже, а пока не нашёлся — открыт технический алерт. Рейсы, сохранённые до этой
миграции, получат прицеп со следующим событием trip.updated.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TECH_TRIP_UNIT = "TECH-TRIP-UNIT"


def upgrade() -> None:
    op.add_column("trips", sa.Column("tms_trailer_id", sa.Text(), nullable=True, comment="TPRICEP.KPRIC из снимка"))
    op.add_column("trips", sa.Column("trailer_plate", sa.Text(), nullable=True, comment="Госномер прицепа из снимка"))
    # Проверка по расписанию ищет открытые рейсы без трекера: индекс только по открытым рейсам.
    op.create_index(
        "ix_trips_open_planned_start", "trips", ["planned_start"], postgresql_where=sa.text("status = 'open'")
    )
    op.execute(
        sa.text(
            "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
            "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings) "
            "VALUES (:code, :title, 'high', 0, 0, 'all_required', true, 'escalate_normally', :template, 0, "
            "CAST(:settings AS jsonb)) ON CONFLICT (code) DO NOTHING"
        ).bindparams(
            code=TECH_TRIP_UNIT,
            title="Рейс без трекера PFT: прицеп не сопоставлен с трекером",
            template="TECH-TRIP-UNIT:trip:{trip_id}",
            settings=json.dumps({}),
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM alert_types WHERE code = :code AND NOT EXISTS (SELECT 1 FROM alerts WHERE type_code = :code)"
        ).bindparams(code=TECH_TRIP_UNIT)
    )
    op.drop_index("ix_trips_open_planned_start", table_name="trips")
    op.drop_column("trips", "trailer_plate")
    op.drop_column("trips", "tms_trailer_id")
