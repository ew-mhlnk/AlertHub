"""Индекс чтения алертов для API: лента от новых к старым (ТЗ 7.1, 7.2; NFR-1).

Фильтр по рейсу идёт через trips.tms_trip_id (уникальный) и ix_alerts_trip_id — новых индексов не нужно.

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Страницы GET /alerts идут курсором по (triggered_at, id) от новых к старым.
    op.create_index("ix_alerts_triggered_at_id", "alerts", [sa.text("triggered_at DESC"), sa.text("id DESC")])


def downgrade() -> None:
    op.drop_index("ix_alerts_triggered_at_id", table_name="alerts")
