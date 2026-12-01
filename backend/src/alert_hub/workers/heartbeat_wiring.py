"""Сборка внешнего «пульса» для воркера (AGENTS 4, п. 26): цикл раз в интервал и закрытие HTTP-клиента.

Пульс шлёт каждая реплика воркера: для внешнего мониторинга это нормально — важно, что хоть один пульс
приходит, а пропадают они, только когда ни одна реплика не может работать.
"""

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from alert_hub.adapters.broker.health import BrokerProbe
from alert_hub.adapters.cache.client import build_redis
from alert_hub.adapters.cache.health import RedisProbe
from alert_hub.adapters.cache.heartbeat_log import RedisHeartbeatLog
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.health import DatabaseProbe
from alert_hub.adapters.observability.heartbeat import HttpHeartbeatSender
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.application.use_cases.check_readiness import CheckReadiness
from alert_hub.application.use_cases.send_heartbeat import SendHeartbeat
from alert_hub.config import HeartbeatSettings, Settings


@dataclass(frozen=True, slots=True)
class HeartbeatLoop:
    """Отправляет пульс сразу после старта и затем каждые interval_sec до остановки воркера."""

    send: SendHeartbeat
    interval_sec: float
    closers: tuple[Callable[[], Awaitable[None]], ...]

    async def run(self, stop: asyncio.Event) -> None:
        """Цикл пульса; ошибки внутри SendHeartbeat не останавливают цикл. При остановке закрывает соединения."""
        try:
            while not stop.is_set():
                await self.send.execute()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=self.interval_sec)
        finally:
            for close in self.closers:
                await close()


def build_heartbeat(settings: Settings, heartbeat: HeartbeatSettings) -> HeartbeatLoop | None:
    """None — адрес пульса не задан. Свои соединения: проверка готовности не зависит от занятого пула воркера."""
    if heartbeat.url is None:
        return None
    engine = build_engine(settings.database_url)
    redis = build_redis(settings.redis_url)
    probes = (
        DatabaseProbe(engine),
        BrokerProbe(settings.rabbitmq_url, timeout_sec=settings.health_timeout_sec),
        RedisProbe(redis),
    )
    readiness = CheckReadiness(probes, timeout_sec=settings.health_timeout_sec)
    http = httpx.AsyncClient(timeout=heartbeat.timeout_sec, follow_redirects=False)
    sender = HttpHeartbeatSender(http, heartbeat.url)
    send = SendHeartbeat(readiness, sender, RedisHeartbeatLog(redis), SystemClock())
    return HeartbeatLoop(send, heartbeat.interval_sec, (http.aclose, redis.aclose, engine.dispose))
