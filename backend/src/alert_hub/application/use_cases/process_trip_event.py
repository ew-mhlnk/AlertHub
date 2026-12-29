"""Сценарий приёма событий TmsBridge: рейсы, заказы и сотрудники (ТЗ 5.7; AGENTS 4, п. 13; NFR-1).

Как и телеметрия: дедупликация по message_id, ack только после коммита, битое — в DLQ с TECH-DLQ.
"""

from dataclasses import dataclass

import structlog

from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.telemetry import DeadLetter, InvalidTelemetryError, RawTelemetry
from alert_hub.application.ports.tms import TmsEvent, TripEventParser, TripEventStore
from alert_hub.application.use_cases.apply_employee import ApplyEmployee
from alert_hub.application.use_cases.apply_order import ApplyOrder
from alert_hub.application.use_cases.apply_trip_snapshot import ApplyTripSnapshot
from alert_hub.application.use_cases.cancel_order import CancelOrder
from alert_hub.application.use_cases.cancel_trip import CancelTrip
from alert_hub.application.use_cases.process_telemetry import IngestionOutcome
from alert_hub.application.use_cases.reject_message import RejectMessage
from alert_hub.domain.identity.tms_employee import EmployeeEvent
from alert_hub.domain.models.order_event import OrderEvent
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
    apply_order: ApplyOrder
    apply_employee: ApplyEmployee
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
        structlog.contextvars.bind_contextvars(message_id=str(event.message_id), tms_trip_id=_trip_id(event))
        try:
            return await self._accept(event)
        finally:
            structlog.contextvars.unbind_contextvars("message_id", "tms_trip_id")

    async def _accept(self, event: TmsEvent) -> IngestionOutcome:
        async with self._deps.unit_of_work() as unit_of_work:
            # Две копии TmsBridge дают один message_id: вторая отсекается здесь (AGENTS 4, п. 13).
            if not await unit_of_work.tms_messages.register(event.message_id, event.occurred_at):
                logger.info("trip_event_duplicate")
                return IngestionOutcome.DUPLICATE
            if isinstance(event, OrderEvent):
                await self._deps.apply_order.execute(unit_of_work, event)
            elif isinstance(event, EmployeeEvent):
                await self._deps.apply_employee.execute(unit_of_work, event)
            else:
                await self._apply_trip(unit_of_work, event)
            await unit_of_work.commit()
        return IngestionOutcome.ACCEPTED

    async def _apply_trip(self, store: TripEventStore, event: TripEvent) -> None:
        if event.kind is TripEventKind.ORDER_CANCELLED:
            await self._deps.cancel_order.execute(store, event)
        elif event.kind is TripEventKind.CANCELLED:
            await self._deps.cancel_trip.execute(store, event)
        else:
            await self._deps.apply_snapshot.execute(store, event)


def _trip_id(event: TmsEvent) -> str | None:
    return event.tms_trip_id if isinstance(event, TripEvent) else None
