"""Порт проверки зависимости для /health/ready (AGENTS 4, п. 29; 9.5)."""

from typing import Protocol


class HealthProbe(Protocol):
    """Проверка одной зависимости: БД, брокер, кэш."""

    @property
    def name(self) -> str:
        """Имя зависимости в ответе /health/ready (database, broker, cache)."""
        ...

    async def check(self) -> None:
        """Выполняет реальный запрос к зависимости. Любое исключение означает «недоступна»."""
        ...
