"""Redis: горячий кэш LastSeen (ТЗ 6.2; AGENTS 4, пп. 3, 25). Только redis.asyncio (AGENTS 1)."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime

from redis.asyncio import Redis

from alert_hub.domain.models.unit import LastSeen

LAST_SEEN_KEY = "alerthub:last_seen"
"""Один hash на все трекеры: поле — [unit_id, sensor], значение — время показания и приёма."""

_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"

# Сравнение и запись в одной Lua-операции: две реплики не затрут свежее время более старым (AGENTS 9.2).
# Строки времени одного формата в UTC сравниваются как текст в том же порядке, что и сами моменты.
_REMEMBER_IF_NEWER = """
local current = redis.call('HGET', KEYS[1], ARGV[1])
if current then
  local known = cjson.decode(current)
  if known['recorded_at'] >= ARGV[2] then
    return 0
  end
end
redis.call('HSET', KEYS[1], ARGV[1], ARGV[3])
return 1
"""


class RedisLastSeenCache:
    """Реализация LastSeenCache."""

    def __init__(self, redis: Redis, key: str = LAST_SEEN_KEY) -> None:
        self._redis = redis
        self._key = key
        self._script = redis.register_script(_REMEMBER_IF_NEWER)

    async def remember_all(self, records: Sequence[LastSeen]) -> None:
        """Обновляет записи одной пачкой запросов."""
        if not records:
            return
        async with self._redis.pipeline(transaction=False) as pipeline:
            for record in records:
                recorded_at = _format(record.last_recorded_at)
                value = json.dumps({"recorded_at": recorded_at, "received_at": _format(record.last_received_at)})
                await self._script(keys=[self._key], args=[_field(record), recorded_at, value], client=pipeline)
            await pipeline.execute()

    async def snapshot(self) -> Sequence[LastSeen]:
        """Все записи кэша — для сброса в PostgreSQL."""
        stored = await self._redis.hgetall(self._key)  # type: ignore[misc]
        return [_parse(field, value) for field, value in stored.items()]

    async def seen(self, unit_id: str, sensor: str) -> LastSeen | None:
        """Одна запись по трекеру и датчику или None — данных ещё не было."""
        field = json.dumps([unit_id, sensor], ensure_ascii=False)
        value = await self._redis.hget(self._key, field)  # type: ignore[misc]
        return None if value is None else _parse(field, value)


def _field(record: LastSeen) -> str:
    return json.dumps([record.unit_id, record.sensor], ensure_ascii=False)


def _format(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(_TIME_FORMAT)


def _parse(field: bytes | str, value: bytes | str) -> LastSeen:
    unit_id, sensor = json.loads(field)
    times = json.loads(value)
    return LastSeen(
        unit_id=str(unit_id),
        sensor=str(sensor),
        last_recorded_at=datetime.strptime(times["recorded_at"], _TIME_FORMAT).replace(tzinfo=UTC),
        last_received_at=datetime.strptime(times["received_at"], _TIME_FORMAT).replace(tzinfo=UTC),
    )
