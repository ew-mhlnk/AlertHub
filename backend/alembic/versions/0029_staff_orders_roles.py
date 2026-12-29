"""Сотрудники вне рейсов, заказы вне рейсов и роли в справочнике (D-15, D-16, D-18).

- recipient_roles: код роли, название и коды должностей TMS. Список ролей больше не зашит в ограничениях:
  матрица, дежурные и пороги молчания ссылаются на справочник. У назначений алерта ссылки нет: журнал
  старых алертов не должен мешать убрать роль.
- employees.position_code — должность для роли; tms_version — чтобы старое событие не перезаписало новое.
- tms_orders: заказ вне открытого рейса и его менеджер. По нему просьба о гигиене находит получателя.
- TECH-TRIP-TEMP и TECH-TRIP-DATES: ключ по заказу, а не по рейсу. Заказ проверяется ещё до рейса, и при выходе
  в рейс просьба должна остаться той же. Номера рейса в тексте может не быть, поэтому текст называет заказ.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from alert_hub.adapters.db.migration_columns import created_at, foreign_uuid, one_of, text_array, utc_time

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES: tuple[tuple[str, str], ...] = (
    ("driver", "Водитель рейса"),
    ("manager", "Менеджер рейса"),
    ("dispatcher", "Дежурный диспетчер"),
    ("security", "Служба безопасности"),
    ("tech", "Техслужба"),
    ("admin", "Администратор"),
)
ALL_ROLES = tuple(code for code, _title in ROLES)
DUTY_ROLES = ("dispatcher", "security", "tech", "admin")
ROLE_TABLES: dict[str, tuple[str, ...]] = {
    "recipient_rules": ALL_ROLES,
    "role_assignments": DUTY_ROLES,
    "liveness_thresholds": ALL_ROLES,
}
"""Таблица → роли, которые разрешало прежнее ограничение (нужны для отката)."""

ORDER_KEYED = ("TECH-TRIP-TEMP", "TECH-TRIP-DATES")
TRIP_WORDS = "Рейс {tms_trip_id}, заказ {tms_order_id}"
ORDER_WORDS = "Заказ {tms_order_id}"
TRIP_SUBJECT = ", рейс {tms_trip_id}"
ORDER_SUBJECT = ", заказ {tms_order_id}"


def upgrade() -> None:
    _create_roles()
    op.add_column(
        "employees", sa.Column("position_code", sa.Text(), nullable=True, comment="TSOTR.KDOL, код должности")
    )
    op.add_column("employees", utc_time("tms_version", nullable=True))
    op.create_index("ix_employees_position_code", "employees", ["position_code"])
    op.create_table(
        "tms_orders",
        sa.Column("tms_order_id", sa.Text(), primary_key=True, comment="TZACAZ.KZAC"),
        sa.Column("state", sa.Text(), nullable=False),
        foreign_uuid("manager_id", "employees.id", nullable=True, ondelete="SET NULL"),
        utc_time("snapshot_version"),
        created_at(),
        one_of("state", ("waiting", "in_trip", "gone"), "ck_tms_orders_state"),
    )
    _set_dedup("trip:{trip_id}", "order:{order_id}")
    _set_words(TRIP_WORDS, ORDER_WORDS, "body")
    _set_words(TRIP_SUBJECT, ORDER_SUBJECT, "subject")


def _create_roles() -> None:
    op.create_table(
        "recipient_roles",
        sa.Column("code", sa.Text(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        text_array("position_codes"),
    )
    insert = sa.text("INSERT INTO recipient_roles (code, title) VALUES (:code, :title)")
    for code, title in ROLES:
        op.execute(insert.bindparams(code=code, title=title))
    op.execute("INSERT INTO directory_heads (directory) VALUES ('recipient_roles') ON CONFLICT (directory) DO NOTHING")
    for table in ROLE_TABLES:
        op.drop_constraint(f"ck_{table}_role", table, type_="check")
        op.create_foreign_key(f"fk_{table}_role", table, "recipient_roles", ["role"], ["code"])
    op.drop_constraint("ck_alert_assignments_role", "alert_assignments", type_="check")


def _set_dedup(old: str, new: str) -> None:
    update = sa.text("UPDATE alert_types SET dedup_template = :new WHERE code = :code AND dedup_template = :old")
    for code in ORDER_KEYED:
        op.execute(update.bindparams(code=code, old=f"{code}:{old}", new=f"{code}:{new}"))


def _set_words(old: str, new: str, column: str) -> None:
    op.execute(
        sa.text(
            f"UPDATE notification_templates SET {column} = replace({column}, :old, :new) "
            "WHERE alert_type_code IN ('TECH-TRIP-TEMP', 'TECH-TRIP-DATES', 'TECH-TRIP-POINT')"
        ).bindparams(old=old, new=new)
    )


def downgrade() -> None:
    _set_words(ORDER_SUBJECT, TRIP_SUBJECT, "subject")
    _set_words(ORDER_WORDS, TRIP_WORDS, "body")
    _set_dedup("order:{order_id}", "trip:{trip_id}")
    op.drop_table("tms_orders")
    op.drop_index("ix_employees_position_code", table_name="employees")
    op.drop_column("employees", "tms_version")
    op.drop_column("employees", "position_code")
    # Прежняя схема не знает новых ролей: их строки в справочниках удаляются, а журнал назначений остаётся.
    for table, allowed in ROLE_TABLES.items():
        op.drop_constraint(f"fk_{table}_role", table, type_="foreignkey")
        roles = ", ".join(f"'{role}'" for role in allowed)
        op.execute(f"DELETE FROM {table} WHERE role NOT IN ({roles})")
        op.create_check_constraint(f"ck_{table}_role", table, f"role IN ({roles})")
    all_roles = ", ".join(f"'{role}'" for role in ALL_ROLES)
    op.execute(
        "ALTER TABLE alert_assignments ADD CONSTRAINT ck_alert_assignments_role "
        f"CHECK (role IS NULL OR role IN ({all_roles})) NOT VALID"
    )
    op.execute("DELETE FROM directory_heads WHERE directory = 'recipient_roles'")
    op.drop_table("recipient_roles")
