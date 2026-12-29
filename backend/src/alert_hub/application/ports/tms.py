"""Порт разбора событий TmsBridge по контракту contracts/tms-events.schema.json (ТЗ 5.7; AGENTS 4, п. 13)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.employees import EmployeeRepository, TripResponsibleRepository
from alert_hub.application.ports.processed_messages import ProcessedMessageRegistry
from alert_hub.application.ports.rules_store import RulesStore
from alert_hub.application.ports.trips import UnitRepository
from alert_hub.domain.identity.tms_employee import EmployeeEvent
from alert_hub.domain.models.order_event import OrderEvent, OrderState
from alert_hub.domain.models.trip_event import TripEvent

type TmsEvent = TripEvent | OrderEvent | EmployeeEvent
"""Любое событие exchange tms.events после проверки по контракту."""


@dataclass(frozen=True, slots=True)
class TmsOrder:
    """Заказ вне открытого рейса: состояние и менеджер. Поля заказа не хранятся, проверяется последнее событие."""

    tms_order_id: str
    state: OrderState
    manager_id: UUID | None
    snapshot_version: datetime


class TmsOrderRepository(Protocol):
    """Заказы TMS, о которых сообщило order.updated (D-18)."""

    async def find(self, tms_order_id: str) -> TmsOrder | None:
        """Сохранённое состояние заказа."""
        ...

    async def save(self, order: TmsOrder) -> bool:
        """False — уже сохранено более новое состояние. manager_id = None прежнего менеджера не стирает."""
        ...

    async def is_in_open_trip(self, tms_order_id: str) -> bool:
        """Есть ли заказ среди неотменённых заданий открытого рейса."""
        ...


class TripEventParser(Protocol):
    """Проверяет событие по JSON Schema и превращает его в доменную модель."""

    def parse(self, routing_key: str, body: bytes) -> TmsEvent:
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
    def tms_orders(self) -> TmsOrderRepository:
        """Заказы вне открытых рейсов и их менеджеры (D-18)."""
        ...

    @property
    def tms_messages(self) -> ProcessedMessageRegistry:
        """Дедупликация событий TmsBridge по message_id (AGENTS 4, п. 13)."""
        ...
