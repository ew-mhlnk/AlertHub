"""Технические алерты TECH-* (сообщение в DLQ, неудачный дозапрос): обычные типы справочника (AGENTS 4, пп. 1, 14; D-8).

Один открытый алерт на поток или трекер; каждое следующее событие — запись в его журнал (FR-14).
Уведомление администраторам подключается на этапе 3.
"""

from dataclasses import dataclass

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.dedup import DedupValues, render_dedup_key
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert

logger = structlog.get_logger(__name__)

TECH_DLQ = "TECH-DLQ"
TECH_GAP = "TECH-GAP"


@dataclass(frozen=True, slots=True)
class TechnicalIssue:
    """Что случилось. values — значения для шаблона ключа; details — подробности для журнала."""

    values: DedupValues
    details: tuple[tuple[str, str], ...] = ()


class RaiseTechnicalAlert:
    """Открывает технический алерт или дописывает повтор в журнал открытого."""

    def __init__(self, opener: OpenAlert, journal: RecordAlertEvent, clock: Clock) -> None:
        self._opener = opener
        self._journal = journal
        self._clock = clock

    async def execute(self, store: TechnicalAlertStore, issue: TechnicalIssue) -> None:
        """Тип выключен в справочнике — алерт не создаётся (только лог)."""
        alert_type = (await store.alert_types.load_active()).get(issue.values.type_code)
        if alert_type is None:
            logger.warning("technical_alert_type_inactive", type_code=issue.values.type_code)
            return
        dedup_key = render_dedup_key(alert_type.dedup_template, issue.values)
        now = self._clock.now()
        open_alert = await store.alerts.find_open_by_dedup_key(dedup_key)
        if open_alert is not None:
            change = AlertChange(open_alert, AlertEvent.VIOLATION_REPEATED, now, issue.details)
            await self._journal.execute(store, change)
            return
        new_alert = NewAlert(
            alert_type=alert_type,
            dedup_key=dedup_key,
            triggered_at=now,
            directory_revision=await store.alert_types.revision(),
            unit_id=issue.values.unit_id,
        )
        await self._opener.execute(store, new_alert, issue.details)
