"""Отбраковка сообщения: запись в dlq_messages и технический алерт TECH-DLQ (ТЗ 5.2; AGENTS 3, п. 4; 4, п. 14)."""

from collections.abc import Callable
from typing import Protocol

import structlog

from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.ports.telemetry import DeadLetter, DeadLetterRecorder
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.application.use_cases.raise_technical_alert import TECH_DLQ, RaiseTechnicalAlert, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues

logger = structlog.get_logger(__name__)


class RejectStore(UnitOfWork, TechnicalAlertStore, Protocol):
    """Транзакция, в которой пишутся отбракованное сообщение и технический алерт."""

    @property
    def dead_letters(self) -> DeadLetterRecorder:
        """dlq_messages."""
        ...


class RejectMessage:
    """Битое сообщение не выбрасывается молча: оно сохраняется для разбора, а разработчики получают алерт."""

    def __init__(self, unit_of_work: Callable[[], RejectStore], technical_alerts: RaiseTechnicalAlert) -> None:
        self._unit_of_work = unit_of_work
        self._technical_alerts = technical_alerts

    async def execute(self, dead_letter: DeadLetter) -> None:
        """Одна транзакция: запись в DLQ и алерт коммитятся вместе."""
        values = DedupValues(type_code=TECH_DLQ, source=dead_letter.source, routing_key=dead_letter.routing_key)
        details = (("message_id", dead_letter.message_id or ""), ("error", dead_letter.error[:500]))
        async with self._unit_of_work() as unit_of_work:
            await unit_of_work.dead_letters.record(dead_letter)
            await self._technical_alerts.execute(unit_of_work, TechnicalIssue(values, details))
            await unit_of_work.commit()
        logger.error("message_rejected", source=dead_letter.source, routing_key=dead_letter.routing_key,
                     reason=dead_letter.error)  # fmt: skip
