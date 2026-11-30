"""Порты рейсов и трекеров (ТЗ 5.6, 5.7, 6.1; AGENTS 4, пп. 4, 8)."""

from datetime import datetime
from typing import Protocol

from alert_hub.domain.models.trip import Trip
from alert_hub.domain.models.unit import Unit, UnitSequence


class TripRepository(Protocol):
    """Рейсы TMS с заданиями, критериями, геозонами и периодами трекеров."""

    async def find_by_tms_trip_id(self, tms_trip_id: str) -> Trip | None:
        """Ищет рейс по номеру TMS (TGREIS.KREIS)."""
        ...

    async def find_for_unit_at(self, unit_id: str, recorded_at: datetime) -> Trip | None:
        """Ищет рейс, на котором стоял трекер в момент recorded_at (Binding, перецепки)."""
        ...

    async def save_snapshot(self, trip: Trip) -> None:
        """Сохраняет снимок рейса из события TmsBridge."""
        ...


class UnitRepository(Protocol):
    """Трекеры PFT и их счётчики seq."""

    async def get(self, unit_id: str) -> Unit | None:
        """Возвращает трекер или None, если он ещё не известен."""
        ...

    async def lock(self, unit_id: str) -> None:
        """Заводит трекер, если его ещё нет, и блокирует его строку до конца транзакции.

        Блокировка по трекеру делает проверку seq последовательной, даже если сообщения одного трекера
        обрабатывают несколько реплик одновременно (NFR-4; AGENTS 9.2).
        """
        ...

    async def get_sequence(self, unit_id: str) -> UnitSequence | None:
        """Счётчик seq трекера (вызывать после lock) или None, если сообщений ещё не было."""
        ...

    async def save_sequence(self, sequence: UnitSequence) -> None:
        """Сохраняет счётчик seq трекера."""
        ...

    async def register(self, unit_id: str, plate: str | None) -> bool:
        """Добавляет трекер из реестра PFT или обновляет госномер. True — трекер новый (5.4)."""
        ...
