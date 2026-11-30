"""Транзакция приёма данных: всё, что пишут Ingestion, Rules и Alerts, коммитится вместе (NFR-1; AGENTS 3, пп. 3, 5)."""

from collections.abc import Callable, Sequence
from typing import Protocol

from alert_hub.application.ports.processed_messages import ProcessedMessageRegistry
from alert_hub.application.ports.scheduled_jobs import ScheduledJobQueue
from alert_hub.application.ports.telemetry import DeadLetterRecorder
from alert_hub.application.ports.tms import TripEventStore
from alert_hub.application.ports.trips import UnitRepository
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.domain.models.unit import LastSeen


class LastSeenStore(Protocol):
    """LastSeen в PostgreSQL: сюда периодически сбрасывается горячий кэш Redis (6.2; AGENTS 4, п. 25)."""

    async def save_newer(self, records: Sequence[LastSeen]) -> None:
        """Сохраняет записи; более старое время никогда не затирает более новое."""
        ...


class IngestionUnitOfWork(UnitOfWork, TripEventStore, Protocol):
    """Одна транзакция PostgreSQL и репозитории, которые в ней работают.

    Приём данных, правила и алерты пишут в одну транзакцию: сообщение подтверждается только
    после коммита всего результата, включая алерты и журнал (NFR-1).
    """

    @property
    def processed_messages(self) -> ProcessedMessageRegistry:
        """Дедупликация по message_id (NFR-2)."""
        ...

    @property
    def units(self) -> UnitRepository:
        """Трекеры и их seq."""
        ...

    @property
    def jobs(self) -> ScheduledJobQueue:
        """Отложенные задачи (дозапрос, сверка)."""
        ...

    @property
    def dead_letters(self) -> DeadLetterRecorder:
        """Отбракованные сообщения (dlq_messages)."""
        ...

    @property
    def last_seen(self) -> LastSeenStore:
        """LastSeen в PostgreSQL."""
        ...


IngestionUnitOfWorkFactory = Callable[[], IngestionUnitOfWork]
"""Каждый вызов открывает новую транзакцию."""
