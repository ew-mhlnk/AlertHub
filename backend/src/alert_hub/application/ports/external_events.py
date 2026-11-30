"""Порт приёма событий внешних систем в едином формате: POST /api/v1/events (ТЗ 7.1; AGENTS 4, п. 13)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from alert_hub.application.ports.liveness import MaintenanceUnitOfWork
from alert_hub.application.ports.processed_messages import ProcessedMessageRegistry
from alert_hub.domain.journal.timeline import Actor


@dataclass(frozen=True, slots=True)
class ExternalEvent:
    """Событие по contracts/events.schema.json. payload — как прислал источник; разбирает обработчик типа."""

    event_id: str
    source: str
    type: str
    occurred_at: datetime
    subject_kind: str
    subject_id: str
    payload: Mapping[str, object]


class ExternalEventUnitOfWork(MaintenanceUnitOfWork, Protocol):
    """Транзакция события: отметка «принято» и изменения обработчика коммитятся вместе (NFR-2)."""

    @property
    def api_events(self) -> ProcessedMessageRegistry:
        """Принятые события по (source, event_id)."""
        ...


ExternalEventUnitOfWorkFactory = Callable[[], ExternalEventUnitOfWork]
"""Каждый вызов открывает новую транзакцию."""


class InvalidEventError(Exception):
    """Тип неизвестен или данные события не подходят его типу: ответ 422 (событие не теряется молча)."""


class ExternalEventHandler(Protocol):
    """Обработчик одного типа события. Новый тип — новый класс и строка в реестре (принцип 3.3)."""

    async def apply(self, unit_of_work: ExternalEventUnitOfWork, event: ExternalEvent, actor: Actor) -> None:
        """Применяет событие в открытой транзакции. Ошибка данных — InvalidEventError."""
        ...
