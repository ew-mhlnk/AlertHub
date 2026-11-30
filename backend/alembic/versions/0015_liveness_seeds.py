"""Этап 5: стартовые записи справочников контроля молчания (FR-7…FR-10; ТЗ 10.1; AGENTS 4, пп. 1, 25).

Значения — допущения по умолчанию, правятся через справочники без деплоя (FR-11). Миграция только заводит
записи и не перезаписывает существующие.

- Пороги трекера (ТЗ 10.1): в рейсе 30 мин → диспетчер, 2 ч → менеджер; вне рейса 1 день → диспетчер,
  3 дня → техслужба. Пороги датчика (FR-9) — только в рейсе, 30 мин: вне рейса установка законно выключена,
  и молчание датчиков на стоянке — не нарушение. Нужен контроль вне рейса — добавить строку справочника.
- Типы FR-7…FR-10 и матрица получателей: FR-7 — техслужба, затем администратор; FR-8, FR-9 — диспетчер
  (следующие ступени добавляет лестница порогов); FR-10 — техслужба.

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HOUR = 3600
DAY = 24 * HOUR
# subject, context, level, silence_sec, role.
THRESHOLDS: tuple[tuple[str, str, int, int, str], ...] = (
    ("tracker", "in_trip", 0, 30 * 60, "dispatcher"),
    ("tracker", "in_trip", 1, 2 * HOUR, "manager"),
    ("tracker", "off_trip", 0, DAY, "dispatcher"),
    ("tracker", "off_trip", 1, 3 * DAY, "tech"),
    ("sensor", "in_trip", 0, 30 * 60, "dispatcher"),
)
# code, title, severity, dedup_template.
ALERT_TYPES: tuple[tuple[str, str, str, str], ...] = (
    ("FR-7", "Нет связи с PFT", "critical", "FR-7:pft"),
    ("FR-8", "Трекер молчит", "medium", "FR-8:unit:{unit_id}"),
    ("FR-9", "Датчик молчит", "medium", "FR-9:unit:{unit_id}:s:{sensor}"),
    ("FR-10", "Неверное время на трекере", "low", "FR-10:unit:{unit_id}"),
)
# code, level, role, sla_sec, channels, fallback_channel.
RECIPIENTS: tuple[tuple[str, int, str, int, str, str | None], ...] = (
    ("FR-7", 0, "tech", 900, "{telegram}", "mail"),
    ("FR-7", 1, "admin", 900, "{mail}", None),
    ("FR-8", 0, "dispatcher", HOUR, "{mail}", None),
    ("FR-9", 0, "dispatcher", HOUR, "{mail}", None),
    ("FR-10", 0, "tech", DAY, "{mail}", None),
)
LINK_LINE = "\nОтветить: {reaction_url}"
# code, channel, subject, body.
TEMPLATES: tuple[tuple[str, str, str | None, str], ...] = (
    ("FR-7", "mail", "Alert Hub, {severity}: {alert_title}",
     "{alert_title}: нет heartbeat от PFT.\nВремя: {triggered_at}\n"
     "Алерты «трекер молчит» и «датчик молчит» не создаются, пока связь не восстановится." + LINK_LINE),
    ("FR-7", "telegram", None, "{alert_title}: нет heartbeat от PFT.\nВремя: {triggered_at}"),
    ("FR-8", "mail", "Alert Hub, {severity}: {alert_title} {unit_id}",
     "{alert_title}\nТрекер: {unit_id}\nРейс: {tms_trip_id}\nВремя: {triggered_at}" + LINK_LINE),
    ("FR-9", "mail", "Alert Hub, {severity}: {alert_title} {unit_id}/{sensor}",
     "{alert_title}\nТрекер: {unit_id}, датчик {sensor}\nРейс: {tms_trip_id}\nВремя: {triggered_at}" + LINK_LINE),
    ("FR-10", "mail", "Alert Hub, {severity}: {alert_title} {unit_id}",
     "{alert_title}: время показаний трекера неправдоподобно, правила по ним не запускаются.\n"
     "Трекер: {unit_id}\nВремя: {triggered_at}" + LINK_LINE),
)  # fmt: skip
PARAMETERS: tuple[tuple[str, int, str], ...] = (
    ("pft_heartbeat_timeout_sec", 120, "Нет heartbeat PFT дольше стольких секунд — FR-7 (ТЗ 4.1: 2 минуты)"),
    ("liveness_check_interval_sec", 60, "Как часто проверять связь с PFT и молчание трекеров и датчиков, с"),
    ("liveness_grace_sec", 600, "Пауза FR-8/FR-9 после восстановления связи с PFT и после старта воркера (п. 25)"),
)


def upgrade() -> None:
    insert_threshold = sa.text(
        "INSERT INTO liveness_thresholds (id, subject, context, level, silence_sec, role) VALUES "
        "(gen_random_uuid(), :subject, :context, :level, :silence, :role) ON CONFLICT DO NOTHING"
    )
    for subject, context, level, silence, role in THRESHOLDS:
        op.execute(insert_threshold.bindparams(subject=subject, context=context, level=level, silence=silence,
                                               role=role))  # fmt: skip
    _seed_alert_types()
    _seed_recipients()
    _seed_templates()
    insert_parameter = sa.text(
        "INSERT INTO parameters (key, value, description) VALUES (:key, CAST(:value AS jsonb), :description) "
        "ON CONFLICT (key) DO NOTHING"
    )
    for key, value, description in PARAMETERS:
        op.execute(insert_parameter.bindparams(key=key, value=json.dumps(value), description=description))


def _seed_alert_types() -> None:
    insert = sa.text(
        "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
        "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings) "
        "VALUES (:code, :title, :severity, 0, 0, 'any', true, 'escalate_normally', :template, 0, "
        "CAST('{}' AS jsonb)) ON CONFLICT (code) DO NOTHING"
    )
    for code, title, severity, template in ALERT_TYPES:
        op.execute(insert.bindparams(code=code, title=title, severity=severity, template=template))


def _seed_recipients() -> None:
    insert = sa.text(
        "INSERT INTO recipient_rules (id, alert_type_code, level, role, sla_sec, reaction_required, channels, "
        "fallback_channel) VALUES (gen_random_uuid(), :code, :level, :role, :sla, true, CAST(:channels AS text[]), "
        ":fallback) ON CONFLICT (alert_type_code, level, role) DO NOTHING"
    )
    for code, level, role, sla, channels, fallback in RECIPIENTS:
        op.execute(insert.bindparams(code=code, level=level, role=role, sla=sla, channels=channels,
                                     fallback=fallback))  # fmt: skip


def _seed_templates() -> None:
    insert = sa.text(
        "INSERT INTO notification_templates (id, alert_type_code, purpose, channel, locale, subject, body) "
        "VALUES (gen_random_uuid(), :code, 'alert', :channel, 'ru', :subject, :body) "
        "ON CONFLICT ON CONSTRAINT uq_notification_templates_key DO NOTHING"
    )
    for code, channel, subject, body in TEMPLATES:
        op.execute(insert.bindparams(code=code, channel=channel, subject=subject, body=body))


def downgrade() -> None:
    codes = [alert_type[0] for alert_type in ALERT_TYPES]
    op.execute(sa.text("DELETE FROM parameters WHERE key = ANY(:keys)").bindparams(
        keys=[key for key, _value, _description in PARAMETERS]))  # fmt: skip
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
    op.execute("DELETE FROM liveness_thresholds")
