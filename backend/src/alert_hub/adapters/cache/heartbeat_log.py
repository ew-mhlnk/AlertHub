"""Redis: время последнего успешного внешнего «пульса» (AGENTS 4, п. 26) и метрика его возраста.

Пульс шлёт воркер, а /metrics отдаёт API, поэтому время хранится в общем Redis. Потеря Redis не мешает
самому пульсу (п. 25): пропадёт только метрика, и сработает правило «источник метрик недоступен».
"""

from collections.abc import Sequence
from datetime import datetime

from redis.asyncio import Redis

from alert_hub.application.ports.metrics import MetricSample

LAST_SENT_KEY = "alerthub:heartbeat:last_sent"
KEY_TTL_SEC = 7 * 24 * 3600


class RedisHeartbeatLog:
    """Реализация HeartbeatLog и MetricsSource."""

    source_name = "redis"

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def mark_sent(self, at: datetime) -> None:
        """Пишет время отправки (unix-секунды)."""
        await self._client.set(LAST_SENT_KEY, str(at.timestamp()), ex=KEY_TTL_SEC)

    async def collect(self) -> Sequence[MetricSample]:
        """alerthub_heartbeat_last_sent_timestamp_seconds; пусто — пульс ещё не уходил или не настроен."""
        raw = await self._client.get(LAST_SENT_KEY)
        if raw is None:
            return []
        return [MetricSample("alerthub_heartbeat_last_sent_timestamp_seconds", float(raw))]
