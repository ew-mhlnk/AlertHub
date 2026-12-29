"""Порты TmsBridge: источник TMS, публикация событий и память об отправленном (AGENTS 2)."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from tms_bridge.events import BridgeEvent, PublishedTrip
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
