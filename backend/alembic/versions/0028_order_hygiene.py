"""Гигиена заказа: TECH-TRIP-DATES, TECH-TRIP-POINT и уточнённый текст TECH-TRIP-TEMP (D-14).

- TECH-TRIP-DATES: в заказе рейса нет плановой даты загрузки или выгрузки.
- TECH-TRIP-POINT: у точки нет координат или радиуса, один алерт на точку. Пока их нет, FR-2 по заказу молчит.
- TECH-TRIP-TEMP теперь срабатывает и на пустой режим, поэтому в тексте просим режим и диапазон и называем
  заказ. Меняется только текст, который не правил администратор.
- order_hygiene_from: «проверка → дата», с какой даты создания заказа проверка действует. Пусто — для всех.
Все три просьбы получает менеджер рейса, через 30 минут без реакции — диспетчер.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HALF_HOUR = 30 * 60
TECH_TRIP_TEMP = "TECH-TRIP-TEMP"
# code, title, dedup_template, просьба, что не работает без поля.
TYPES: tuple[tuple[str, str, str, str, str], ...] = (
    ("TECH-TRIP-DATES", "В заказе нет даты загрузки или выгрузки", "TECH-TRIP-DATES:trip:{trip_id}",
     "Рейс {tms_trip_id}, заказ {tms_order_id}: не указана дата загрузки или выгрузки. "
     "Заполните её в TMS — алерт закроется сам.",
     "Без дат нельзя понять, что машина опаздывает."),
    ("TECH-TRIP-POINT", "У точки загрузки или выгрузки нет координат", "TECH-TRIP-POINT:point:{point}",
     "Рейс {tms_trip_id}, заказ {tms_order_id}: у точки загрузки или выгрузки не заполнены координаты и радиус. "
     "Заполните точку в TMS — алерт закроется сам.",
     "Пока координат нет, открытие двери в пути по этому заказу не контролируется."),
)  # fmt: skip
RECIPIENTS: tuple[tuple[int, str, str, str | None], ...] = (
    (0, "manager", "{telegram}", "mail"),
    (1, "dispatcher", "{mail}", None),
)
SUBJECT = "Alert Hub: {alert_title}, рейс {tms_trip_id}"

OLD_ASK = "В заказе рейса {tms_trip_id} не проставлена температура. Поставьте её в TMS — алерт закроется сам."
OLD_TEXTS = {
    "mail": OLD_ASK + "\nПока температуры нет, выход за диапазон по этому рейсу не контролируется.\n"
    "Время: {triggered_at}\nОтветить: {reaction_url}",
    "telegram": OLD_ASK + "\nВремя: {triggered_at}",
}
NEW_ASK = (
    "Рейс {tms_trip_id}, заказ {tms_order_id}: не заполнены режим или диапазон температуры. "
    "Заполните их в TMS — алерт закроется сам."
)
NEW_TEXTS = {
    "mail": NEW_ASK + "\nПока диапазона нет, выход за него по этому заказу не контролируется.\n"
    "Время: {triggered_at}\nОтветить: {reaction_url}",
    "telegram": NEW_ASK + "\nВремя: {triggered_at}",
}
HYGIENE_KEY = "order_hygiene_from"
HYGIENE_DESCRIPTION = (
    "Гигиена заказа: с какой даты создания заказа действует проверка, "
    'например {"TECH-TRIP-DATES": "2027-01-15"}; нет ключа — проверяются все заказы'
)


def upgrade() -> None:
    for code, title, template, ask, consequence in TYPES:
        _insert_type(code, title, template)
        mail = f"{ask}\n{consequence}\nВремя: {{triggered_at}}\nОтветить: {{reaction_url}}"
        _insert_template(code, "mail", SUBJECT, mail)
        _insert_template(code, "telegram", None, f"{ask}\nВремя: {{triggered_at}}")
    _replace_texts(OLD_TEXTS, NEW_TEXTS)
    op.execute(
        sa.text(
            "INSERT INTO parameters (key, value, description) VALUES (:key, CAST('{}' AS jsonb), :description) "
            "ON CONFLICT (key) DO NOTHING"
        ).bindparams(key=HYGIENE_KEY, description=HYGIENE_DESCRIPTION)
    )


def _insert_type(code: str, title: str, template: str) -> None:
    op.execute(
        sa.text(
            "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
            "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings, "
            "digest_allowed) VALUES (:code, :title, 'high', 0, 0, 'any', true, 'escalate_normally', :template, 0, "
            "CAST('{}' AS jsonb), false) ON CONFLICT (code) DO NOTHING"
        ).bindparams(code=code, title=title, template=template)
    )
    insert_rule = sa.text(
        "INSERT INTO recipient_rules (id, alert_type_code, level, role, sla_sec, reaction_required, channels, "
        "fallback_channel) VALUES (gen_random_uuid(), :code, :level, :role, :sla, true, CAST(:channels AS text[]), "
        ":fallback) ON CONFLICT (alert_type_code, level, role) DO NOTHING"
    )
    for level, role, channels, fallback in RECIPIENTS:
        op.execute(insert_rule.bindparams(code=code, level=level, role=role, sla=HALF_HOUR, channels=channels,
                                          fallback=fallback))  # fmt: skip


def _insert_template(code: str, channel: str, subject: str | None, body: str) -> None:
    op.execute(
        sa.text(
            "INSERT INTO notification_templates (id, alert_type_code, purpose, channel, locale, subject, body) "
            "VALUES (gen_random_uuid(), :code, 'alert', :channel, 'ru', :subject, :body) "
            "ON CONFLICT ON CONSTRAINT uq_notification_templates_key DO NOTHING"
        ).bindparams(code=code, channel=channel, subject=subject, body=body)
    )


def _replace_texts(old: dict[str, str], new: dict[str, str]) -> None:
    update = sa.text(
        "UPDATE notification_templates SET body = :new WHERE alert_type_code = :code AND purpose = 'alert' "
        "AND channel = :channel AND body = :old"
    )
    for channel, body in old.items():
        op.execute(update.bindparams(code=TECH_TRIP_TEMP, channel=channel, old=body, new=new[channel]))


def downgrade() -> None:
    codes = [row[0] for row in TYPES]
    op.execute(sa.text("DELETE FROM parameters WHERE key = :key").bindparams(key=HYGIENE_KEY))
    _replace_texts(NEW_TEXTS, OLD_TEXTS)
    op.execute(
        sa.text("DELETE FROM notification_templates WHERE alert_type_code = ANY(:codes)").bindparams(codes=codes)
    )
    op.execute(sa.text("DELETE FROM recipient_rules WHERE alert_type_code = ANY(:codes)").bindparams(codes=codes))
    op.execute(
        sa.text(
            "DELETE FROM alert_types WHERE code = ANY(:codes) AND NOT EXISTS "
            "(SELECT 1 FROM alerts WHERE alerts.type_code = alert_types.code)"
        ).bindparams(codes=codes)
    )
