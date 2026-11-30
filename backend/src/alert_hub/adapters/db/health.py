"""Проверка PostgreSQL для /health/ready: реальный запрос SELECT 1."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


class DatabaseProbe:
    """Реализация HealthProbe для PostgreSQL."""

    name = "database"

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def check(self) -> None:
        """Выполняет SELECT 1; ошибка соединения пробрасывается наверх."""
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
