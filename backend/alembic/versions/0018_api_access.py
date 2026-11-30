"""Параметры общих механизмов API: лимит частоты запросов на клиента (ТЗ 7.2; AGENTS 4, п. 25; FR-11).

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PARAMETERS: tuple[tuple[str, object, str], ...] = (
    (
        "api_rate_limit_per_minute",
        600,
        "Сколько запросов в минуту может сделать один клиент API или пользователь консоли (ТЗ 7.2); сверх — 429",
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
