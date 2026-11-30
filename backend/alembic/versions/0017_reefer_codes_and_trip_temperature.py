"""Коды REGIMHOU по живой базе TMS и тип TECH-TRIP-TEMP «Рефрейс без температуры» (ТЗ 4.1.1, 10.2; D-9).

- reefer_mode_codes: в метаданных TMS (TZACAZ_BUFFER.REGIMHOU) коды описаны как 1 — None, 2 — Start/Stop,
  3 — Continuous. Start/Stop — это автоматический режим Alert Hub, Continuous — постоянный. Коды 0 и 1
  не сопоставлены: режим не задан, FR-1b по ним не проверяется. Значение меняется, только если в справочнике
  ещё стоит прежнее допущение миграции 0009: правку администратора миграция не перезаписывает.
- TECH-TRIP-TEMP: рефзадание, в заказе которого температура не выставлена (в TMS это 0..0). Получает менеджер
  рейса, через 30 минут без реакции — диспетчер. Закрывается сам, когда TMS пришлёт снимок с температурой.

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REEFER_MODE_CODES = "reefer_mode_codes"
OLD_CODES = {"0": "auto", "1": "continuous"}
OLD_DESCRIPTION = "Коды TIREIS.REGIMHOU → режим установки (4.1.1, не подтверждено)"
NEW_CODES = {"2": "auto", "3": "continuous"}
NEW_DESCRIPTION = "Коды TIREIS.REGIMHOU → режим установки: 2 Start/Stop, 3 Continuous; 0 и 1 — режим не задан"

TECH_TRIP_TEMP = "TECH-TRIP-TEMP"
TITLE = "Рефрейс без температуры: в заказе не проставлена температура"
HALF_HOUR = 30 * 60
# level, role, sla_sec, channels, fallback_channel.
RECIPIENTS: tuple[tuple[int, str, int, str, str | None], ...] = (
    (0, "manager", HALF_HOUR, "{telegram}", "mail"),
    (1, "dispatcher", HALF_HOUR, "{mail}", None),
)
ASK = "В заказе рейса {tms_trip_id} не проставлена температура. Поставьте её в TMS — алерт закроется сам."
# channel, subject, body.
TEMPLATES: tuple[tuple[str, str | None, str], ...] = (
    ("mail", "Alert Hub: {alert_title}, рейс {tms_trip_id}",
     ASK + "\nПока температуры нет, выход за диапазон по этому рейсу не контролируется.\n"
     "Время: {triggered_at}\nОтветить: {reaction_url}"),
    ("telegram", None, ASK + "\nВремя: {triggered_at}"),
)  # fmt: skip


def upgrade() -> None:
    _replace_codes(OLD_CODES, NEW_CODES, NEW_DESCRIPTION)
    op.execute(
        sa.text(
            "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
            "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings, "
            "digest_allowed) VALUES (:code, :title, 'high', 0, 0, 'any', true, 'escalate_normally', :template, 0, "
            "CAST('{}' AS jsonb), false) ON CONFLICT (code) DO NOTHING"
        ).bindparams(code=TECH_TRIP_TEMP, title=TITLE, template="TECH-TRIP-TEMP:trip:{trip_id}")
    )
    insert_rule = sa.text(
        "INSERT INTO recipient_rules (id, alert_type_code, level, role, sla_sec, reaction_required, channels, "
        "fallback_channel) VALUES (gen_random_uuid(), :code, :level, :role, :sla, true, CAST(:channels AS text[]), "
        ":fallback) ON CONFLICT (alert_type_code, level, role) DO NOTHING"
    )
    for level, role, sla, channels, fallback in RECIPIENTS:
        op.execute(insert_rule.bindparams(code=TECH_TRIP_TEMP, level=level, role=role, sla=sla, channels=channels,
                                          fallback=fallback))  # fmt: skip
    insert_template = sa.text(
        "INSERT INTO notification_templates (id, alert_type_code, purpose, channel, locale, subject, body) "
        "VALUES (gen_random_uuid(), :code, 'alert', :channel, 'ru', :subject, :body) "
        "ON CONFLICT ON CONSTRAINT uq_notification_templates_key DO NOTHING"
    )
    for channel, subject, body in TEMPLATES:
        op.execute(insert_template.bindparams(code=TECH_TRIP_TEMP, channel=channel, subject=subject, body=body))


def _replace_codes(old: dict[str, str], new: dict[str, str], description: str) -> None:
    op.execute(
        sa.text(
            "UPDATE parameters SET value = CAST(:new AS jsonb), description = :description "
            "WHERE key = :key AND value = CAST(:old AS jsonb)"
        ).bindparams(key=REEFER_MODE_CODES, old=json.dumps(old), new=json.dumps(new), description=description)
    )


def downgrade() -> None:
    codes = [TECH_TRIP_TEMP]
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
    _replace_codes(NEW_CODES, OLD_CODES, OLD_DESCRIPTION)
