"""Выбор типов документов в консоли: какие не проверять (AGENTS 10, D-23).

Сначала список пуст, то есть проверяются все типы, как и раньше.

Revision ID: 0033
Revises: 0032
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEY = "documents_unchecked_types"
VALUE: dict[str, list[str]] = {"driver": [], "tractor": [], "trailer": []}
DESCRIPTION = "Типы документов, которые не проверяются: водителя, тягача и прицепа. Остальные проверяются все"


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO parameters (key, value, description) VALUES (:key, CAST(:value AS jsonb), :description) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(key=KEY, value=json.dumps(VALUE), description=DESCRIPTION)
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM parameters WHERE key = :key").bindparams(key=KEY))
