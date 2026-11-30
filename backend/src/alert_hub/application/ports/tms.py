"""Порт разбора событий TmsBridge по контракту contracts/tms-events.schema.json (ТЗ 5.7; AGENTS 4, п. 13)."""

from typing import Protocol

from alert_hub.application.ports.employees import EmployeeRepository, TripResponsibleRepository
from alert_hub.application.ports.processed_messages import ProcessedMessageRegistry
from alert_hub.application.ports.rules_store import RulesStore
from alert_hub.application.ports.trips import UnitRepository
from alert_hub.domain.models.trip_event import TripEvent


class TripEventParser(Protocol):
    """Проверяет событие по JSON Schema и превращает его в TripEvent."""

    def parse(self, routing_key: str, body: bytes) -> TripEvent:
        """Возвращает событие или бросает InvalidTelemetryError с понятной причиной (сообщение уйдёт в DLQ)."""
        ...


class TripEventStore(RulesStore, Protocol):
    """Всё, что меняет событие рейса, в одной транзакции: рейс, трекеры (блокировка) и алерты."""

    @property
    def units(self) -> UnitRepository:
        """Трекеры: сопоставление прицепа и блокировка на время повторного прогона правил."""
        ...

    @property
    def employees(self) -> EmployeeRepository:
        """Карточки сотрудников из снимка рейса (5.9)."""
        ...

    @property
    def trip_responsibles(self) -> TripResponsibleRepository:
        """Водитель и менеджер рейса — получатели алертов (FR-30)."""
        ...

    @property
    def tms_messages(self) -> ProcessedMessageRegistry:
        """Дедупликация событий TmsBridge по message_id (AGENTS 4, п. 13)."""
        ...
