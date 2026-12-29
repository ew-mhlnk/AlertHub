"""PostgreSQL: справочник alert_types и его ревизия (FR-11; AGENTS 4, пп. 1, 7, 22)."""

import json
from collections.abc import Mapping
from typing import Any

import structlog
from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.statuses import ClosingPolicy, LatePolicy
from alert_hub.domain.directories.consistency import WORKING_HOURS_KEY
from alert_hub.domain.models.enums import Severity
from alert_hub.domain.notifications.duty_schedule import DutySchedule, DutyScheduleError, parse_duty_schedule
from alert_hub.domain.rules.rule import RuleSettings

logger = structlog.get_logger(__name__)

_COLUMNS = (
    "code, title, default_severity, trigger_delay_sec, auto_resolve_window_sec, closing_policy, auto_resolvable, "
    "late_policy, dedup_template, evidence_before_sec, rule_settings, digest_allowed, notify_all_levels, "
    f"urgent, CASE WHEN office_hours THEN (SELECT value FROM parameters WHERE key = '{WORKING_HOURS_KEY}') END "
    "AS working_hours"
)
_LOAD_ACTIVE = text(f"SELECT {_COLUMNS} FROM alert_types WHERE active")
_GET = text(f"SELECT {_COLUMNS} FROM alert_types WHERE code = :code")
_REVISION = text("SELECT revision FROM directory_heads WHERE directory = 'alert_types'")


class SqlAlertTypes:
    """Реализация AlertTypeCatalog. Читается в той же транзакции, что и создание алерта (AGENTS 4, п. 22)."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def load_active(self) -> Mapping[str, AlertType]:
        """Активные типы по коду."""
        rows = await self._connection.execute(_LOAD_ACTIVE)
        return {row.code: _alert_type(row) for row in rows}

    async def get(self, code: str) -> AlertType | None:
        """Тип по коду, даже выключенный: по нему живут уже открытые алерты."""
        row = (await self._connection.execute(_GET, {"code": code})).first()
        return None if row is None else _alert_type(row)

    async def revision(self) -> int:
        """Ревизия справочника; до первой правки через API — 0."""
        row = (await self._connection.execute(_REVISION)).first()
        return 0 if row is None else int(row.revision)


def _alert_type(row: Row[Any]) -> AlertType:
    settings = json.loads(row.rule_settings) if isinstance(row.rule_settings, str) else dict(row.rule_settings)
    return AlertType(
        code=row.code,
        default_severity=Severity(row.default_severity),
        closing_policy=ClosingPolicy(row.closing_policy),
        auto_resolvable=row.auto_resolvable,
        late_policy=LatePolicy(row.late_policy),
        dedup_template=row.dedup_template,
        evidence_before_sec=row.evidence_before_sec,
        rule_settings=RuleSettings(
            trigger_delay_sec=row.trigger_delay_sec,
            auto_resolve_window_sec=row.auto_resolve_window_sec,
            hysteresis=float(settings.get("hysteresis", 0)),
            setpoint_tolerance=int(settings.get("setpoint_tolerance", 0)),
        ),
        title=row.title,
        digest_allowed=row.digest_allowed,
        notify_all_levels=row.notify_all_levels,
        urgent=row.urgent,
        working_hours=_working_hours(row.working_hours),
    )


def _working_hours(raw: Any) -> DutySchedule | None:
    if raw is None:
        return None
    try:
        return parse_duty_schedule(json.loads(raw) if isinstance(raw, str) else raw)
    except (DutyScheduleError, AttributeError) as error:
        # Ошибка в графике не должна прятать алерты: сообщаем круглосуточно.
        logger.error("working_hours_invalid", error=str(error))
        return None
