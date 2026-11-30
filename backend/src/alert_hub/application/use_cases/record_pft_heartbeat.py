"""Приём heartbeat PFT из очереди alerthub.pft.heartbeat (FR-7, FR-15; ТЗ 5.1, п. 5; 5.2; AGENTS 4, п. 25).

Heartbeat не привязан к трекеру: нет ни seq, ни ProcessedMessage. Повтор того же heartbeat безвреден —
время в pft_link только растёт. Невалидный heartbeat уходит в DLQ, как любое битое сообщение (AGENTS 3, п. 4).
"""

from dataclasses import dataclass
from datetime import datetime

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import (
    HeartbeatParser,
    LivenessParametersSource,
    LivenessUnitOfWork,
    LivenessUnitOfWorkFactory,
)
from alert_hub.application.ports.telemetry import DeadLetter, InvalidTelemetryError, RawTelemetry
from alert_hub.application.use_cases.pft_link_alert import PftLinkAlert
from alert_hub.application.use_cases.process_telemetry import PFT_SOURCE, IngestionOutcome
from alert_hub.application.use_cases.reject_message import RejectMessage
from alert_hub.domain.liveness.link import grace_after, heartbeat_time, is_fresh_heartbeat, is_link_lost

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RecordPftHeartbeatDependencies:
    """Порты сценария."""

    unit_of_work: LivenessUnitOfWorkFactory
    parser: HeartbeatParser
    parameters: LivenessParametersSource
    clock: Clock
    link_alert: PftLinkAlert
    reject: RejectMessage


class RecordPftHeartbeat:
    """Запоминает heartbeat; если связь была потеряна — закрывает FR-7 и ставит паузу FR-8/FR-9."""

    def __init__(self, dependencies: RecordPftHeartbeatDependencies) -> None:
        self._deps = dependencies

    async def execute(self, raw: RawTelemetry) -> IngestionOutcome:
        """ACCEPTED — записано и закоммичено (можно ack); REJECTED — в DLQ; исключение — повторить."""
        try:
            sent_at = self._deps.parser.parse(raw.routing_key, raw.body)
        except InvalidTelemetryError as error:
            dead_letter = DeadLetter(PFT_SOURCE, raw.routing_key, error.message_id, error.reason, raw.body)
            await self._deps.reject.execute(dead_letter)
            logger.error("pft_heartbeat_rejected", reason=error.reason)
            return IngestionOutcome.REJECTED
        now = self._deps.clock.now()
        heartbeat_at = heartbeat_time(sent_at, now)
        async with self._deps.unit_of_work() as unit_of_work:
            await self._record(unit_of_work, heartbeat_at)
            await unit_of_work.commit()
        return IngestionOutcome.ACCEPTED

    async def _record(self, unit_of_work: LivenessUnitOfWork, heartbeat_at: datetime) -> None:
        parameters = await self._deps.parameters.load()
        now = self._deps.clock.now()
        state = await unit_of_work.pft_link.lock()
        await unit_of_work.pft_link.record_heartbeat(heartbeat_at)
        if not is_fresh_heartbeat(heartbeat_at, now, parameters.heartbeat_timeout):
            return  # старый heartbeat из очереди после простоя: связь он не подтверждает
        if is_link_lost(state, now, parameters.heartbeat_timeout):
            # Связь только что вернулась: PFT дошлёт накопленное, LastSeen догонит не сразу — пауза (п. 25).
            await unit_of_work.pft_link.set_grace(grace_after(state.silence_grace_until, now, parameters.grace))
        await self._deps.link_alert.resolve(unit_of_work, now)
