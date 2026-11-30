"""Redis: счётчик запросов автора в окне фиксированной длины (ТЗ 7.2; AGENTS 4, п. 25).

Счёт и срок жизни ключа ставятся одним Lua-скриптом: две реплики API не потеряют EXPIRE между командами.
"""

from redis.asyncio import Redis
from redis.exceptions import RedisError

from alert_hub.application.ports.rate_limit import CounterUnavailableError, WindowCount

KEY_PREFIX = "alerthub:rate"
_INCREMENT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {count, ttl}
"""


class RedisRequestCounter:
    """Реализация RequestCounter. Окно начинается с первого запроса автора и живёт window_sec секунд."""

    def __init__(self, redis: Redis) -> None:
        self._script = redis.register_script(_INCREMENT)

    async def increment(self, caller_key: str, window_sec: int) -> WindowCount:
        """Учитывает запрос; Redis недоступен — CounterUnavailableError."""
        try:
            count, ttl = await self._script(keys=[f"{KEY_PREFIX}:{caller_key}"], args=[window_sec])
        except (RedisError, OSError) as error:
            raise CounterUnavailableError(str(error)) from error
        return WindowCount(count=int(count), resets_in_sec=max(int(ttl), 0))
