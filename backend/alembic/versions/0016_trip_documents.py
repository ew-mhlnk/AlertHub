"""Этап 6: документы рейса (FR-5, FR-6, FR-20…FR-22; ТЗ 5.8; AGENTS 4, пп. 1, 9).

- trips.tms_tractor_id, trips.tms_driver_id — тягач (TPUTLIST.KAVTO) и водитель (TSOTR.ID) из снимка рейса:
  по ним раз в сутки проверяются документы активных рейсов. Копию самих документов Alert Hub не хранит.
- scheduled_jobs.kind = documents_check — проверка одного рейса после trip.opened / trip.closed и из обхода.
- Типы FR-5, FR-6, TECH-DOCS, матрица получателей, шаблоны и параметры. Значения — допущения по умолчанию,
  правятся через справочники без деплоя (FR-11); существующие записи миграция не перезаписывает.
  FR-5 и FR-6 закрываются только вручную (ТЗ 4.1). Первым получает диспетчер: до открытия рейса водителя
  и менеджера в Alert Hub ещё нет. Сроки предупреждения для дат TSOTR — 30 дней, для прочих без
  TVADOK.DAYEND — 14 дней; «сегодня» — по местному времени TMS.

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_JOB_KINDS = (
    "escalation",
    "send_notification",
    "send_webhook",
    "gap_recovery",
    "reconcile",
    "documents_daily_check",
    "maintenance_expiry",
    "retention",
    "last_seen_flush",
    "liveness_check",
)
NEW_JOB_KINDS = (*OLD_JOB_KINDS, "documents_check")
HOUR = 3600
DAY = 24 * HOUR
TRIP_TEMPLATE = "{type_code}:trip:{trip_id} || {type_code}:crew:{crew}"
# code, title, severity, auto_resolvable, dedup_template.
ALERT_TYPES: tuple[tuple[str, str, str, bool, str], ...] = (
    ("FR-5", "Документ просрочен", "high", False, TRIP_TEMPLATE),
    ("FR-6", "Документ истекает", "low", False, TRIP_TEMPLATE),
    ("TECH-DOCS", "Хранилище документов недоступно", "high", True, "TECH-DOCS:source"),
)
# code, level, role, sla_sec, channels, fallback_channel.
RECIPIENTS: tuple[tuple[str, int, str, int, str, str | None], ...] = (
    ("FR-5", 0, "dispatcher", 30 * 60, "{mail}", None),
    ("FR-5", 1, "manager", 30 * 60, "{telegram}", "mail"),
    ("FR-6", 0, "dispatcher", DAY, "{mail}", None),
    ("TECH-DOCS", 0, "admin", HOUR, "{mail}", None),
)
DOCUMENTS_NOTE = "Какие документы и до какого числа — в журнале алерта."
LINK_LINE = "\nОтветить: {reaction_url}"
# code, channel, subject, body.
TEMPLATES: tuple[tuple[str, str, str | None, str], ...] = (
    ("FR-5", "mail", "Alert Hub, {severity}: {alert_title}, рейс {tms_trip_id}",
     "{alert_title}: у водителя, тягача или прицепа рейса {tms_trip_id} истёк срок документа.\n"
     "Время проверки: {triggered_at}\n" + DOCUMENTS_NOTE + LINK_LINE),
    ("FR-5", "telegram", None,
     "{alert_title}: рейс {tms_trip_id}, срок документа истёк.\nВремя проверки: {triggered_at}"),
    ("FR-6", "mail", "Alert Hub: {alert_title}, рейс {tms_trip_id}",
     "{alert_title}: у водителя, тягача или прицепа рейса {tms_trip_id} скоро истекает срок документа.\n"
     "Время проверки: {triggered_at}\n" + DOCUMENTS_NOTE + LINK_LINE),
    ("TECH-DOCS", "mail", "Alert Hub, {severity}: {alert_title}",
     "{alert_title}: TmsBridge не отдаёт документы, проверка перед рейсом отвечает 503.\n"
     "Время: {triggered_at}" + LINK_LINE),
)  # fmt: skip
TSOTR_DATES = ("MED", "MEDSPR", "VOD_MEJ", "VIEZD", "SHENG", "PRDEL")
PARAMETERS: tuple[tuple[str, object, str], ...] = (
    ("documents_timezone", "Europe/Minsk", "Часовой пояс дат документов TMS, IANA: от него считается «сегодня»"),
    ("documents_warn_days_default", 14, "За сколько дней предупреждать (FR-6), если TMS не прислала TVADOK.DAYEND"),
    ("documents_warn_days_by_type", dict.fromkeys(TSOTR_DATES, 30),
     "За сколько дней предупреждать по типу документа: даты TSOTR, у которых нет TVADOK.DAYEND (ТЗ 5.8)"),
    ("documents_daily_check_hour", 6, "В котором часу по местному времени проверять документы активных рейсов"),
)  # fmt: skip


def _kinds_check(kinds: Sequence[str]) -> str:
    quoted = ", ".join(f"'{kind}'" for kind in kinds)
    return f"kind IN ({quoted})"


def upgrade() -> None:
    op.add_column("trips", sa.Column("tms_tractor_id", sa.Text(), nullable=True))
    op.add_column("trips", sa.Column("tms_driver_id", sa.Text(), nullable=True))
    op.drop_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", type_="check")
    op.create_check_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", _kinds_check(NEW_JOB_KINDS))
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
        "VALUES (:code, :title, :severity, 0, 0, 'any', :auto_resolvable, 'escalate_normally', :template, 0, "
        "CAST('{}' AS jsonb)) ON CONFLICT (code) DO NOTHING"
    )
    for code, title, severity, auto_resolvable, template in ALERT_TYPES:
        op.execute(insert.bindparams(code=code, title=title, severity=severity, auto_resolvable=auto_resolvable,
                                     template=template))  # fmt: skip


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
    op.execute("DELETE FROM scheduled_jobs WHERE kind = 'documents_check'")
    op.drop_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", type_="check")
    op.create_check_constraint("ck_scheduled_jobs_kind", "scheduled_jobs", _kinds_check(OLD_JOB_KINDS))
    op.drop_column("trips", "tms_driver_id")
    op.drop_column("trips", "tms_tractor_id")
