"""Канал «Личный кабинет», срочные типы и отметка об открытии алерта (D-17, D-19).

- channel = cabinet разрешён в матрице, шаблонах, назначениях и журнале доставки. В матрицу канал не добавляется:
  где он нужен, решает администратор в правилах «Кто получает».
- alert_types.urgent: температура, выключенная камера, дверь, тревожная кнопка, сигнализация. Одного кабинета
  для них мало, сообщение должно прийти и другим каналом.
- alert_assignments.opened_at: когда сотрудник открыл алерт в кабинете. На SLA не влияет.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from alert_hub.adapters.db.migration_columns import utc_time

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_CHANNELS = ("mail", "viber", "telegram", "truckoffice", "webhook")
NEW_CHANNELS = (*OLD_CHANNELS, "cabinet")
URGENT_TYPES = ("FR-1", "FR-1c", "FR-2", "FR-3", "FR-4")
CABINET_BODY = "{alert_title}\nРейс: {tms_trip_id}\nЗаказ: {tms_order_id}\nВремя: {triggered_at}\n{late_note}"


def upgrade() -> None:
    _drop_channel_checks()
    for table in ("recipient_rules", "alert_assignments"):
        op.create_check_constraint(f"ck_{table}_channels", table, f"channels <@ {_array(NEW_CHANNELS)}")
    for table in ("notification_templates", "deliveries"):
        op.create_check_constraint(f"ck_{table}_channel", table, f"channel = ANY({_array(NEW_CHANNELS)})")
    op.add_column("alert_types", sa.Column("urgent", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute(
        sa.text("UPDATE alert_types SET urgent = true WHERE code = ANY(:codes)").bindparams(codes=list(URGENT_TYPES))
    )
    op.add_column("alert_assignments", utc_time("opened_at", nullable=True))
    op.execute(
        sa.text(
            "INSERT INTO notification_templates (alert_type_code, purpose, channel, locale, subject, body) "
            "VALUES (NULL, 'alert', 'cabinet', 'ru', '{alert_title}', :body)"
        ).bindparams(body=CABINET_BODY)
    )


def _drop_channel_checks() -> None:
    for table in ("recipient_rules", "alert_assignments"):
        op.drop_constraint(f"ck_{table}_channels", table, type_="check")
    for table in ("notification_templates", "deliveries"):
        op.drop_constraint(f"ck_{table}_channel", table, type_="check")


def _array(channels: tuple[str, ...]) -> str:
    return "ARRAY[" + ", ".join(f"'{channel}'" for channel in channels) + "]::text[]"


def downgrade() -> None:
    op.drop_column("alert_assignments", "opened_at")
    op.drop_column("alert_types", "urgent")
    _drop_channel_checks()
    op.execute("DELETE FROM notification_templates WHERE channel = 'cabinet'")
    op.execute("UPDATE recipient_rules SET fallback_channel = NULL WHERE fallback_channel = 'cabinet'")
    op.execute("UPDATE recipient_rules SET channels = array_remove(channels, 'cabinet')")
    # Правило с одним кабинетом без канала осталось бы немым: возвращаем почту, как в исходной матрице.
    op.execute("UPDATE recipient_rules SET channels = '{mail}', fallback_channel = NULLIF(fallback_channel, 'mail') "
               "WHERE channels = '{}'")  # fmt: skip
    op.execute("UPDATE alert_assignments SET channels = array_remove(channels, 'cabinet') "
               "WHERE 'cabinet' = ANY(channels)")  # fmt: skip
    old = _array(OLD_CHANNELS)
    for table in ("recipient_rules", "alert_assignments"):
        op.create_check_constraint(f"ck_{table}_channels", table, f"channels <@ {old}")
    op.create_check_constraint("ck_notification_templates_channel", "notification_templates", f"channel = ANY({old})")
    # Журнал доставки только добавляется: строки cabinet остаются, поэтому проверка — NOT VALID.
    op.execute(f"ALTER TABLE deliveries ADD CONSTRAINT ck_deliveries_channel CHECK (channel = ANY({old})) NOT VALID")
