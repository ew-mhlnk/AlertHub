"""Этап 2: показания для правил, ход заданий, типы алертов FR-1…FR-4 и TECH-*, параметры правил (ТЗ 4.1, 5.3; FR-11).

Значения справочника — допущения по умолчанию (ТЗ 4.1, AGENTS 4, пп. 1, 7). Они правятся через справочник
без деплоя; миграция только заводит стартовые записи и не перезаписывает уже существующие.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-30
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from alert_hub.adapters.db.migration_columns import created_at, utc_time, uuid_pk

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRIP_KEY = "{type_code}:trip:{trip_id} || {type_code}:unit:{unit_id}"
COMPARTMENT_KEY = "{type_code}:trip:{trip_id}:c{compartment}"

# code, title, severity, trigger_delay_sec (N), auto_resolve_window_sec (M), auto_resolvable, dedup_template,
# evidence_before_sec, rule_settings.
ALERT_TYPES: tuple[tuple[str, str, str, int, int, bool, str, int, dict[str, float]], ...] = (
    ("FR-1", "Температура в камере вне диапазона", "medium", 600, 600, True, COMPARTMENT_KEY, 900, {"hysteresis": 1}),
    ("FR-1a", "Неверный setpoint", "high", 1800, 0, True, COMPARTMENT_KEY, 900, {"setpoint_tolerance": 1}),
    ("FR-1b", "Неверный режим установки", "high", 300, 0, True, "{type_code}:trip:{trip_id}:c-", 900, {}),
    ("FR-1c", "Камера выключена", "high", 300, 0, True, COMPARTMENT_KEY, 900, {}),
    ("FR-2", "Дверь открыта вне геозоны", "medium", 0, 0, True, TRIP_KEY, 300, {}),
    ("FR-3", "Тревожная кнопка", "critical", 0, 0, False, TRIP_KEY, 300, {}),
    ("FR-4", "Сигнализация груза", "critical", 0, 0, False, TRIP_KEY, 300, {}),
    (
        "TECH-DLQ",
        "Сообщение не прошло проверку и ушло в DLQ",
        "high",
        0,
        0,
        False,
        "TECH-DLQ:{source}:{routing_key}",
        0,
        {},
    ),
    ("TECH-GAP", "Дозапрос пропущенных сообщений не удался", "medium", 0, 0, False, "TECH-GAP:unit:{unit_id}", 0, {}),
)

PARAMETERS: tuple[tuple[str, object, str], ...] = (
    ("rules_lookback_sec", 6 * 3600, "На сколько секунд назад от показания правила смотрят окно (больше любых N и M)"),
    (
        "reefer_mode_codes",
        {"0": "auto", "1": "continuous"},
        "Коды TIREIS.REGIMHOU → режим установки (4.1.1, не подтверждено)",
    ),
)


def upgrade() -> None:
    _create_telemetry_readings()
    _create_telemetry_readings_indexes()
    op.add_column("trip_legs", utc_time("unloading_entered_at", nullable=True))
    op.add_column("trip_legs", utc_time("completed_at", nullable=True))
    _seed_alert_types()
    _seed_parameters()


def _create_telemetry_readings() -> None:
    # Показания с верным временем устройства: правила считают по ним окна по recorded_at (FR-12; AGENTS 4, п. 6),
    # а после trip.opened прогоняются заново (п. 20). Срок хранения — справочник retention_policies (этап 7).
    op.create_table(
        "telemetry_readings",
        uuid_pk(),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Text(), sa.ForeignKey("units.unit_id"), nullable=False),
        sa.Column("signal", sa.Text(), nullable=False),
        sa.Column("sensor", sa.Text(), nullable=False),
        sa.Column("compartment", sa.SmallInteger(), nullable=True),
        sa.Column("numeric_value", sa.Float(), nullable=True),
        sa.Column("state_value", sa.Text(), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lon", sa.Float(), nullable=True),
        utc_time("recorded_at"),
        utc_time("received_at"),
        created_at("stored_at"),
        sa.CheckConstraint(
            "compartment IS NULL OR compartment BETWEEN 1 AND 3", name="ck_telemetry_readings_compartment"
        ),
    )


def _create_telemetry_readings_indexes() -> None:
    op.create_index(
        "ix_telemetry_readings_unit_signal_recorded", "telemetry_readings", ["unit_id", "signal", "recorded_at"]
    )
    # Повторная запись того же показания (повтор транзакции) не создаёт дубль.
    op.create_index(
        "uq_telemetry_readings_message_signal",
        "telemetry_readings",
        ["message_id", "signal", "sensor", sa.text("COALESCE(compartment, 0)")],
        unique=True,
    )


def _seed_alert_types() -> None:
    insert = sa.text(
        "INSERT INTO alert_types (code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, "
        "closing_policy, auto_resolvable, late_policy, dedup_template, evidence_before_sec, rule_settings) "
        "VALUES (:code, :title, :severity, :delay, :window, 'all_required', :auto_resolvable, 'escalate_normally', "
        ":template, :evidence_before, CAST(:settings AS jsonb)) ON CONFLICT (code) DO NOTHING"
    )
    for code, title, severity, delay, window, auto_resolvable, template, evidence_before, settings in ALERT_TYPES:
        op.execute(
            insert.bindparams(
                code=code,
                title=title,
                severity=severity,
                delay=delay,
                window=window,
                auto_resolvable=auto_resolvable,
                template=template,
                evidence_before=evidence_before,
                settings=json.dumps(settings),
            )
        )


def _seed_parameters() -> None:
    insert = sa.text(
        "INSERT INTO parameters (key, value, description) VALUES (:key, CAST(:value AS jsonb), :description) "
        "ON CONFLICT (key) DO NOTHING"
    )
    for key, value, description in PARAMETERS:
        op.execute(insert.bindparams(key=key, value=json.dumps(value), description=description))


def downgrade() -> None:
    delete_parameter = sa.text("DELETE FROM parameters WHERE key = :key")
    for key, _value, _description in PARAMETERS:
        op.execute(delete_parameter.bindparams(key=key))
    delete_type = sa.text(
        "DELETE FROM alert_types WHERE code = :code AND NOT EXISTS (SELECT 1 FROM alerts WHERE type_code = :code)"
    )
    for alert_type in ALERT_TYPES:
        op.execute(delete_type.bindparams(code=alert_type[0]))
    op.drop_column("trip_legs", "completed_at")
    op.drop_column("trip_legs", "unloading_entered_at")
    op.drop_table("telemetry_readings")
