"""Проверка Redis для /health/ready: команда PING."""

from redis.asyncio import Redis


class RedisProbe:
    """Реализация HealthProbe для Redis."""

    name = "cache"

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def check(self) -> None:
        """Отправляет PING; ошибка соединения пробрасывается наверх."""
        await self._client.ping()
