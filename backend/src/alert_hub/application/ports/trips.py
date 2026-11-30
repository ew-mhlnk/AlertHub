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

    async def get_sequence_for_update(self, unit_id: str) -> UnitSequence | None:
        """Возвращает счётчик seq трекера с блокировкой строки."""
        ...

    async def save_sequence(self, sequence: UnitSequence) -> None:
        """Сохраняет счётчик seq трекера."""
        ...
