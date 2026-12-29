"""Группа «Заполнение заказа»: просьбы менеджеру отделены от служебных алертов (FR-11, D-14).

Температуру, даты и точку в заказе заполняет менеджер в TMS, а сбои сервиса чинит администратор. Поэтому
TECH-TRIP-TEMP, TECH-TRIP-DATES и TECH-TRIP-POINT переходят из группы service в order. Группа, которую
администратор уже поменял в консоли, не меняется.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORDER_TYPES = ("TECH-TRIP-TEMP", "TECH-TRIP-DATES", "TECH-TRIP-POINT")


def upgrade() -> None:
    _allow("'cargo', 'documents', 'order', 'link', 'service'")
    op.execute(
        sa.text(
            "UPDATE alert_types SET category = 'order' WHERE code = ANY(:codes) AND category = 'service'"
        ).bindparams(codes=list(ORDER_TYPES))
    )


def _allow(categories: str) -> None:
    op.drop_constraint("ck_alert_types_category", "alert_types", type_="check")
    op.create_check_constraint("ck_alert_types_category", "alert_types", f"category IN ({categories})")


def downgrade() -> None:
    op.execute("UPDATE alert_types SET category = 'service' WHERE category = 'order'")
    _allow("'cargo', 'documents', 'link', 'service'")
