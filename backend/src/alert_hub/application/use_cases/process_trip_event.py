"""Сценарий приёма событий TmsBridge: trip.* и order.cancelled (ТЗ 5.7; AGENTS 4, п. 13; NFR-1).

Как и телеметрия: дедупликация по message_id, ack только после коммита, битое — в DLQ с TECH-DLQ.
"""

from dataclasses import dataclass

import structlog

from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.telemetry import DeadLetter, InvalidTelemetryError, RawTelemetry
from alert_hub.application.ports.tms import TripEventParser
from alert_hub.application.use_cases.apply_trip_snapshot import ApplyTripSnapshot
from alert_hub.application.use_cases.cancel_order import CancelOrder
from alert_hub.application.use_cases.cancel_trip import CancelTrip
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome
from alert_hub.application.use_cases.reject_message import RejectMessage
from alert_hub.domain.models.trip_event import TripEvent, TripEventKind

logger = structlog.get_logger(__name__)

TMS_SOURCE = "tms"


@dataclass(frozen=True, slots=True)
class ProcessTripEventDependencies:
    """Порты и сценарии, которые нужны приёму событий рейса."""

    unit_of_work: IngestionUnitOfWorkFactory
    parser: TripEventParser
    apply_snapshot: ApplyTripSnapshot
    cancel_order: CancelOrder
    cancel_trip: CancelTrip
    reject: RejectMessage


class ProcessTripEvent:
    """Проверка по контракту, дедупликация, сохранение рейса и повторный прогон правил."""

    def __init__(self, dependencies: ProcessTripEventDependencies) -> None:
        self._deps = dependencies

    async def execute(self, raw: RawTelemetry) -> IngestionOutcome:
        """Исключение наружу — временный сбой, событие нужно повторить."""
        try:
            event = self._deps.parser.parse(raw.routing_key, raw.body)
        except InvalidTelemetryError as error:
            dead_letter = DeadLetter(TMS_SOURCE, raw.routing_key, error.message_id, error.reason, raw.body)
            await self._deps.reject.execute(dead_letter)
            return IngestionOutcome.REJECTED
        structlog.contextvars.bind_contextvars(message_id=str(event.message_id), tms_trip_id=event.tms_trip_id)
        try:
            return await self._accept(event)
        finally:
            structlog.contextvars.unbind_contextvars("message_id", "tms_trip_id")

    async def _accept(self, event: TripEvent) -> IngestionOutcome:
        async with self._deps.unit_of_work() as unit_of_work:
            # Две копии TmsBridge дают один message_id: вторая отсекается здесь (AGENTS 4, п. 13).
            if not await unit_of_work.tms_messages.register(event.message_id, event.occurred_at):
                logger.info("trip_event_duplicate")
                return IngestionOutcome.DUPLICATE
            if event.kind is TripEventKind.ORDER_CANCELLED:
                await self._deps.cancel_order.execute(unit_of_work, event)
            elif event.kind is TripEventKind.CANCELLED:
                await self._deps.cancel_trip.execute(unit_of_work, event)
            else:
                await self._deps.apply_snapshot.execute(unit_of_work, event)
            await unit_of_work.commit()
        return IngestionOutcome.ACCEPTED
