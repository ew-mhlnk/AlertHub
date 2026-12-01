"""Приём события внешней системы: POST /api/v1/events (ТЗ 7.1; NFR-2; AGENTS 4, п. 13).

Повтор с тем же (source, event_id) ничего не меняет и отвечает duplicate = true: отметка о приёме пишется
в processed_messages в одной транзакции с изменениями обработчика. Неизвестный тип — 422, а не тихий приём.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID, uuid5

import structlog

from alert_hub.application.ports.external_events import (
    ExternalEvent,
    ExternalEventHandler,
    ExternalEventUnitOfWorkFactory,
    InvalidEventError,
)
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)

EVENT_ID_NAMESPACE = UUID("6f1c1d8e-3a52-4f63-9d0e-7b6c2a51e0a4")
"""Пространство имён для message_id события: одинаковые (source, event_id) дают одинаковый UUID."""


@dataclass(frozen=True, slots=True)
class EventAcceptance:
    """Итог приёма: duplicate = True — событие уже было принято раньше."""

    event_id: str
    duplicate: bool


def event_message_id(event: ExternalEvent) -> UUID:
    """Ключ дедупликации события по (source, event_id) (AGENTS 4, п. 13)."""
    return uuid5(EVENT_ID_NAMESPACE, f"{event.source}\n{event.event_id}")


class AcceptExternalEvent:
    """Находит обработчик типа и применяет событие ровно один раз."""

    def __init__(self, unit_of_work: ExternalEventUnitOfWorkFactory, handlers: Mapping[str, ExternalEventHandler]):
        self._unit_of_work = unit_of_work
        self._handlers = dict(handlers)

    async def execute(self, event: ExternalEvent, actor: Actor) -> EventAcceptance:
        """Ошибки: InvalidEventError (422) и ошибки обработчика (например, UnknownUnitError — 404)."""
        handler = self._handlers.get(event.type)
        if handler is None:
            raise InvalidEventError(f"Неизвестный тип события {event.type}; поддерживаются: {sorted(self._handlers)}")
        async with self._unit_of_work() as unit_of_work:
            if not await unit_of_work.api_events.register(event_message_id(event), event.occurred_at):
                logger.info("external_event_duplicate", source=event.source, event_type=event.type)
                return EventAcceptance(event.event_id, duplicate=True)
            await handler.apply(unit_of_work, event, actor)
            await unit_of_work.commit()
        logger.info("external_event_accepted", source=event.source, event_type=event.type)
        return EventAcceptance(event.event_id, duplicate=False)
