"""Консоль администрирования без правки кода: роли пользователей, отключение каналов сотруднику, привязка мессенджера.

- console_users — роли пользователей консоли, выданные в самой консоли. Пользователь заводится при первом входе;
  пока строки нет, действуют роли из токена SSO (так первый администратор входит без настройки БД).
- employees.muted_channels — каналы, по которым сотруднику не слать (адрес считается отсутствующим, FR-51).
- messenger_link_codes — одноразовые коды привязки Telegram по ссылке t.me/<бот>?start=<код>; хранится только хэш.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from alert_hub.adapters.db.migration_columns import created_at, foreign_uuid, one_of, text_array, utc_time

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "console_users",
        sa.Column("subject", sa.Text(), primary_key=True),
        sa.Column("display_name", sa.Text(), nullable=True),
        text_array("roles"),
        utc_time("last_seen_at", nullable=True),
        sa.Column("updated_by", sa.Text(), nullable=True),
        utc_time("roles_updated_at", nullable=True),
        created_at(),
        sa.CheckConstraint(
            "roles <@ ARRAY['viewer', 'operator', 'admin', 'auditor']::text[]", name="ck_console_users_roles"
        ),
    )
    op.add_column("employees", text_array("muted_channels"))
    op.create_table(
        "messenger_link_codes",
        sa.Column("code_hash", sa.Text(), primary_key=True),
        foreign_uuid("employee_id", "employees.id", ondelete="CASCADE"),
        sa.Column("system", sa.Text(), nullable=False),
        utc_time("expires_at"),
        utc_time("used_at", nullable=True),
        created_at(),
        one_of("system", ("telegram",), "ck_messenger_link_codes_system"),
    )


def downgrade() -> None:
    op.drop_table("messenger_link_codes")
    op.drop_column("employees", "muted_channels")
    op.drop_table("console_users")
