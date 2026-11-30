"""Этап 3: стартовые записи справочников уведомлений (FR-30, FR-41, FR-51, FR-53; AGENTS 4, пп. 1, 17, 26).

Значения — допущения по умолчанию; они правятся через справочники без деплоя. Миграция только заводит
стартовые записи и не перезаписывает существующие. Время SLA — FR-41 (0 мин водитель, 15 мин менеджер,
30 мин диспетчер); этап 3 назначает первый уровень, следующие уровни подключает эскалация (этап 4).

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TECH_TYPES: tuple[tuple[str, str, str], ...] = (
    ("TECH-DELIVERY", "Уведомление не доставлено ни одним каналом",
     "TECH-DELIVERY:employee:{employee_id} || TECH-DELIVERY:recipients:{origin_type_code}"),
    ("TECH-EMPLOYEE", "Сотрудник без табельного номера или с дублем номера", "TECH-EMPLOYEE:tms:{tms_employee_id}"),
)  # fmt: skip

RULE_TYPES = ("FR-1", "FR-1a", "FR-1b", "FR-1c", "FR-2", "FR-3", "FR-4")
TECH_RULE_TYPES = ("TECH-DLQ", "TECH-GAP", "TECH-TRIP-UNIT", "TECH-DELIVERY", "TECH-EMPLOYEE")
# level, role, sla_sec, reaction_required, channels, fallback_channel.
TRIP_MATRIX: tuple[tuple[int, str, int, bool, tuple[str, ...], str | None], ...] = (
    (0, "driver", 900, True, ("truckoffice",), "telegram"),
    (1, "manager", 900, True, ("telegram",), "mail"),
    (2, "dispatcher", 900, True, ("mail",), None),
)
TECH_MATRIX = ((0, "admin", 3600, True, ("mail",), None),)

ALERT_BODY = (
    "{alert_title}\nКритичность: {severity}\nРейс: {tms_trip_id}\nТрекер: {unit_id}, камера {compartment}\n"
    "Время: {triggered_at}\n{late_note}"
)
LINK_BODY = ALERT_BODY + "\nОтветить: {reaction_url}"
DIGEST_BODY = "Новых алертов: {alert_count}. Ответьте по каждому по ссылке:\n{alert_lines}"
# channel, purpose, subject, body.
TEMPLATES: tuple[tuple[str, str, str | None, str], ...] = (
    ("mail", "alert", "Alert Hub, {severity}: {alert_title}", LINK_BODY),
    ("telegram", "alert", None, ALERT_BODY),
    ("viber", "alert", None, LINK_BODY),
    ("truckoffice", "alert", "{alert_title}", ALERT_BODY),
    ("mail", "digest", "Alert Hub: сводка, алертов {alert_count}", DIGEST_BODY),
    ("telegram", "digest", None, DIGEST_BODY),
    ("viber", "digest", None, DIGEST_BODY),
    ("truckoffice", "digest", "Сводка алертов", DIGEST_BODY),
)

PARAMETERS: tuple[tuple[str, object, str], ...] = (
    ("notification_retry_delays_sec", [10, 60, 300], "Паузы между повторами отправки по одному каналу (FR-51)"),
    ("reaction_link_ttl_sec", 86400, "Срок жизни одноразовой ссылки реакции, с (FR-34)"),
    ("notification_timezone", "Europe/Minsk", "Часовой пояс текста уведомлений, IANA (NFR-6; AGENTS 11.2)"),
    ("digest_window_sec", 600, "Окно подсчёта уведомлений одному получателю для сводки, с (AGENTS 4, п. 26)"),
    ("digest_threshold", 10, "Сколько уведомлений за окно отправляются отдельно; дальше — сводка; 0 — выключено"),
)


def upgrade() -> None:
    _seed_tech_types()
    _seed_rules(RULE_TYPES, TRIP_MATRIX)
    _seed_rules(TECH_RULE_TYPES, TECH_MATRIX)
    _seed_templates()
    insert = sa.text(
        "INSERT INTO parameters (key, value, description) VALUES (:key, CAST(:value AS jsonb), :description) "
        "ON CONFLICT (key) DO NOTHING"
    )
    for key, value, description in PARAMETERS:
        op.execute(insert.bindparams(key=key, value=json.dumps(value), description=description))


def _seed_tech_types() -> None:
    insert = sa.text(
        "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
        "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings, "
        "digest_allowed) VALUES (:code, :title, 'high', 0, 0, 'any', true, 'escalate_normally', :template, 0, "
        "CAST('{}' AS jsonb), false) ON CONFLICT (code) DO NOTHING"
    )
    for code, title, template in TECH_TYPES:
        op.execute(insert.bindparams(code=code, title=title, template=template))


MatrixRow = tuple[int, str, int, bool, tuple[str, ...], str | None]


def _seed_rules(type_codes: Sequence[str], matrix: Sequence[MatrixRow]) -> None:
    insert = sa.text(
        "INSERT INTO recipient_rules (alert_type_code, level, role, sla_sec, reaction_required, channels, "
        "fallback_channel) SELECT :code, :level, :role, :sla, :required, CAST(:channels AS text[]), :fallback "
        "WHERE EXISTS (SELECT 1 FROM alert_types WHERE code = :code) "
        "ON CONFLICT (alert_type_code, level, role) DO NOTHING"
    )
    for code in type_codes:
        for level, role, sla, required, channels, fallback in matrix:
            op.execute(insert.bindparams(code=code, level=level, role=role, sla=sla, required=required,
                                         channels="{" + ",".join(channels) + "}", fallback=fallback))  # fmt: skip


def _seed_templates() -> None:
    insert = sa.text(
        "INSERT INTO notification_templates (alert_type_code, purpose, channel, locale, subject, body) "
        "VALUES (NULL, :purpose, :channel, 'ru', :subject, :body) ON CONFLICT ON CONSTRAINT "
        "uq_notification_templates_key DO NOTHING"
    )
    for channel, purpose, subject, body in TEMPLATES:
        op.execute(insert.bindparams(purpose=purpose, channel=channel, subject=subject, body=body))


def downgrade() -> None:
    delete_parameter = sa.text("DELETE FROM parameters WHERE key = :key")
    for key, _value, _description in PARAMETERS:
        op.execute(delete_parameter.bindparams(key=key))
    op.execute("DELETE FROM notification_templates WHERE alert_type_code IS NULL")
    delete_rules = sa.text("DELETE FROM recipient_rules WHERE alert_type_code = :code")
    for code in (*RULE_TYPES, *TECH_RULE_TYPES):
        op.execute(delete_rules.bindparams(code=code))
    delete_type = sa.text(
        "DELETE FROM alert_types WHERE code = :code AND NOT EXISTS (SELECT 1 FROM alerts WHERE type_code = :code)"
    )
    for code, _title, _template in TECH_TYPES:
        op.execute(delete_type.bindparams(code=code))
