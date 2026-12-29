"""Название должности сотрудника из TMS (D-16).

Роль собирается из должностей, и администратор выбирает их по названию, а не по коду TSOTR.KDOL.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("position_title", sa.Text(), nullable=True, comment="TDOLPROF, должность"))


def downgrade() -> None:
    op.drop_column("employees", "position_title")
