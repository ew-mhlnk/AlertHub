"""Долги ядра этапа 7 (AGENTS 11.3): окно повторного прогона правил — сутки (AGENTS 4, п. 20).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-01
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PARAMETERS: tuple[tuple[str, object, str], ...] = (
    (
        "rules_rerun_lookback_sec",
        86400,
        "Окно повторного прогона правил после позднего trip.opened / trip.updated, с; не меньше rules_lookback_sec",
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
