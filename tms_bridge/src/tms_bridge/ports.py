"""Порты TmsBridge: источник TMS, публикация событий и память об отправленном (AGENTS 2)."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from tms_bridge.events import BridgeEvent, PublishedTrip
from tms_bridge.records import PublishedRecord
from tms_bridge.tms_rows import Row, TmsTrip


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """Запись аудита: какой рейс изменился. source и log_id вместе уникальны."""

    source: str
    log_id: int
    trip_id: str


@dataclass(frozen=True, slots=True)
class TripsRead:
    """Результат чтения. read_at нужен и без единого рейса: по нему датируется отмена удалённого."""

    trips: tuple[TmsTrip, ...]
    read_at: datetime


@dataclass(frozen=True, slots=True)
class RowsRead:
    """Строки сотрудников или заказов и время чтения по часам Oracle: оно же версия события."""

    rows: Sequence[Row]
    read_at: datetime


class TmsSource(Protocol):
    """Чтение TMS. Писать в Oracle TmsBridge не умеет."""

    async def recent_changes(self, window_sec: float) -> Sequence[AuditRecord]:
        """Записи аудита за последние window_sec секунд по часам Oracle."""
        ...

    async def open_trips(self, max_age_days: int) -> TripsRead:
        """Все рейсы с выданным путевым листом, начатые не раньше max_age_days назад."""
        ...

    async def trips_by_ids(self, trip_ids: Iterable[str]) -> TripsRead:
        """Рейсы по номерам в любом состоянии. Удалённого рейса в ответе нет."""
        ...

    async def employees(self, employee_ids: Iterable[int]) -> Mapping[int, Row]:
        """Работающие сотрудники по TSOTR.ID."""
        ...

    async def all_employees(self) -> RowsRead:
        """Все работающие сотрудники."""
        ...

    async def waiting_orders(self, max_age_days: int) -> RowsRead:
        """Неотменённые заказы не старше max_age_days, которых ещё нет в выданном или закрытом рейсе."""
        ...

    async def orders_by_ids(self, order_ids: Iterable[str]) -> RowsRead:
        """Заказы по номерам в любом состоянии. Удалённого заказа в ответе нет."""
        ...


class EventPublisher(Protocol):
    """Отправка событий в tms.events."""

    async def publish(self, event: BridgeEvent) -> None:
        """Возвращается только после подтверждения брокера, иначе — исключение (NFR-1)."""
        ...


class PublishedTrips(Protocol):
    """Память о последней отправке по каждому рейсу."""

    async def get(self, trip_ids: Iterable[str]) -> Mapping[str, PublishedTrip]:
        """Отправленное по этим рейсам; неизвестных рейсов в ответе нет."""
        ...

    async def open_trip_ids(self) -> frozenset[str]:
        """Рейсы, которые Alert Hub считает открытыми."""
        ...

    async def save(self, trip: PublishedTrip) -> None:
        """Запоминает отправленное."""
        ...


class PublishedRecords(Protocol):
    """Память о последней отправке сотрудников или заказов."""

    async def get(self, record_ids: Iterable[str]) -> Mapping[str, PublishedRecord]:
        """Отправленное по этим номерам; неизвестных в ответе нет."""
        ...

    async def tracked_ids(self) -> frozenset[str]:
        """Работающие сотрудники или ждущие заказы — по последней отправке."""
        ...

    async def save(self, record: PublishedRecord) -> None:
        """Запоминает отправленное."""
        ...
