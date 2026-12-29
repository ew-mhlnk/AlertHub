"""Рабочие часы офиса для несрочных типов (D-20).

Просьбы заполнить заказ и алерты о документах ночью и в выходные не приходят, срок ответа в это время не идёт.
Часы задаёт параметр working_hours, а какие типы их соблюдают — признак alert_types.office_hours.
Температура, камера, дверь, тревожная кнопка и сигнализация остаются круглосуточными.
Просьбы, накопленные за ночь, уходят утром все сразу, поэтому им разрешена сводка.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-29
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORDER_TYPES = ("TECH-TRIP-TEMP", "TECH-TRIP-DATES", "TECH-TRIP-POINT")
OFFICE_TYPES = (*ORDER_TYPES, "FR-5", "FR-6")
KEY = "working_hours"
HOURS = {"timezone": "Europe/Minsk", "shifts": [{"weekdays": [1, 2, 3, 4, 5], "from": "08:30", "to": "17:00"}]}
DESCRIPTION = "Рабочие часы офиса: дни недели (1 — понедельник) и время. Их соблюдают типы с признаком office_hours"


def upgrade() -> None:
    op.add_column(
        "alert_types",
        sa.Column("office_hours", sa.Boolean(), nullable=False, server_default=sa.false(),
                  comment="Сообщать только в рабочие часы (параметр working_hours)"),
    )  # fmt: skip
    op.execute(
        sa.text("UPDATE alert_types SET office_hours = true WHERE code = ANY(:codes)").bindparams(
            codes=list(OFFICE_TYPES)
        )
    )
    _allow_digest(True)
    op.execute(
        sa.text(
            "INSERT INTO parameters (key, value, description) VALUES (:key, CAST(:value AS jsonb), :description) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(key=KEY, value=json.dumps(HOURS), description=DESCRIPTION)
    )


def _allow_digest(allowed: bool) -> None:
    update = sa.text("UPDATE alert_types SET digest_allowed = :allowed WHERE code = ANY(:codes)")
    op.execute(update.bindparams(allowed=allowed, codes=list(ORDER_TYPES)))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM parameters WHERE key = :key").bindparams(key=KEY))
    _allow_digest(False)
    op.drop_column("alert_types", "office_hours")
