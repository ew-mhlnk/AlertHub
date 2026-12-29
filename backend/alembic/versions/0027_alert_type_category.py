"""Группа типа алерта: груз и рейс, документы, связь и датчики, служебные (FR-11).

По группе консоль делит алерты на вкладки, поэтому она хранится в справочнике alert_types, а не в коде консоли:
у нового типа группа задаётся вместе с остальными полями (ТЗ 3.3).

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES: dict[str, tuple[str, ...]] = {
    "cargo": ("FR-1", "FR-1a", "FR-1b", "FR-1c", "FR-2", "FR-3", "FR-4"),
    "documents": ("FR-5", "FR-6"),
    "link": ("FR-7", "FR-8", "FR-9", "FR-10"),
}
"""Остальные типы (TECH-*) остаются в группе service — это значение по умолчанию."""


def upgrade() -> None:
    op.add_column("alert_types", sa.Column("category", sa.Text(), nullable=False, server_default="service"))
    op.create_check_constraint(
        "ck_alert_types_category", "alert_types", "category IN ('cargo', 'documents', 'link', 'service')"
    )
    update = sa.text("UPDATE alert_types SET category = :category WHERE code = :code")
    for category, codes in CATEGORIES.items():
        for code in codes:
            op.execute(update.bindparams(category=category, code=code))


def downgrade() -> None:
    op.drop_constraint("ck_alert_types_category", "alert_types")
    op.drop_column("alert_types", "category")
