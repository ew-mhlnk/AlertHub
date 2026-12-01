"""Нагрузка NFR-3 (AGENTS 4, п. 30): сверка seq не трогает трекеры, чьё последнее сообщение ещё может быть в очереди.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-01
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PARAMETERS: tuple[tuple[str, object, str], ...] = (
    (
        "reconcile_in_flight_grace_sec",
        60,
        "Сверка seq (5.4) пропускает трекер, если его последнее сообщение у PFT моложе стольких секунд: "
        "оно ещё может быть в очереди",
    ),
)


def upgrade() -> None:
    insert_parameter = sa.text(
        "INSERT INTO parameters (key, value, description) VALUES (:key, CAST(:value AS jsonb), :description) "
        "ON CONFLICT (key) DO NOTHING"
    )
    for key, value, description in PARAMETERS:
        op.execute(insert_parameter.bindparams(key=key, value=json.dumps(value), description=description))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM parameters WHERE key = ANY(:keys)").bindparams(
        keys=[key for key, _value, _description in PARAMETERS]))  # fmt: skip
