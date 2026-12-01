"""Порты рейсов и трекеров (ТЗ 5.6, 5.7, 6.1; AGENTS 4, пп. 4, 8)."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from alert_hub.domain.binding.leg_progress import LegProgress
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

    async def unit_released_at(self, unit_id: str, before: datetime) -> datetime | None:
        """Когда трекер последний раз сняли с рейса (конец последнего закрытого периода до before).

        Вне рейса правила смотрят показания только после этого момента: нарушение, бывшее в рейсе,
        не должно второй раз всплыть алертом «по трекеру».
        """
        ...

    async def save_snapshot(self, trip: Trip) -> None:
        """Сохраняет снимок рейса: задания, критерии, геозоны, периоды трекеров.

        Ход заданий (въезд в зону выгрузки, выезд) снимок TMS не перезаписывает: его ведёт Alert Hub.
        """
        ...

    async def save_leg_progress(self, progress: LegProgress) -> None:
        """Сохраняет въезд в зону выгрузки или завершение задания (AGENTS 4, п. 8)."""
        ...

    async def list_waiting_for_unit(self, limit: int) -> Sequence[Trip]:
        """Открытые рейсы с известным прицепом, у которых сейчас нет трекера PFT (старые по плану — первыми)."""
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

    async def known_last_seqs(self) -> Mapping[str, int]:
        """last_seq всех трекеров одним запросом, без блокировок: сверка ищет расхождения (NFR-3)."""
        ...

    async def find_by_trailer(self, tms_trailer_id: str, plate: str | None) -> str | None:
        """unit_id трекера прицепа: по сопоставлению TPRICEP.KPRIC, иначе по госномеру из реестра PFT (5.6)."""
        ...

    async def register(self, unit_id: str, plate: str | None) -> bool:
        """Добавляет трекер из реестра PFT или обновляет госномер. True — трекер новый (5.4)."""
        ...
