"""Порты горячего кэша: LastSeen и rate limit в Redis (ТЗ 6.2; AGENTS 4, п. 25).

Потеря Redis не ломает корректность: LastSeen восстанавливается из PostgreSQL.
"""

from collections.abc import Sequence
from typing import Protocol

from alert_hub.domain.models.unit import LastSeen


class LastSeenCache(Protocol):
    """Последние данные по датчикам трекеров."""

    async def remember_all(self, records: Sequence[LastSeen]) -> None:
        """Обновляет записи; каждая меняется, только если новое показание свежее сохранённого."""
        ...

    async def snapshot(self) -> Sequence[LastSeen]:
        """Возвращает все записи — для периодического сброса в PostgreSQL."""
        ...


class RateLimiter(Protocol):
    """Ограничение частоты запросов клиента API (7.2)."""

    async def allow(self, client_id: str, cost: int) -> bool:
        """Можно ли выполнить запрос клиента сейчас."""
        ...
