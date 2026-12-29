"""Воркер уведомлений и эскалаций: своя очередь задач на каждый канал и очередь таймеров SLA.

FR-40, FR-50, FR-51; NFR-4, NFR-5; AGENTS 3, пп. 5, 10. Задачи берутся из scheduled_jobs через SKIP LOCKED;
на каждый канал — свой цикл, поэтому медленный SMTP не задерживает Telegram, и отдельный цикл таймеров
эскалации (EscalationScheduler), который не ждёт отправок. Реплики воркера не берут одну задачу дважды.
"""

import asyncio
import contextlib
import os
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta

import structlog

from alert_hub.adapters.channels.http_outcome import http_client
from alert_hub.adapters.channels.registry import build_channels
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.notification_parameters import SqlNotificationParameters
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs
from alert_hub.config import IngestionSettings, SecuritySettings, Settings
from alert_hub.config_channels import ChannelSettings
from alert_hub.domain.models.enums import Channel
from alert_hub.workers.notification_wiring import (
    NotificationParts,
    build_escalation_handlers,
    build_notification_handlers,
)

logger = structlog.get_logger(__name__)

NOTIFICATION_CHANNELS = (Channel.MAIL, Channel.TELEGRAM, Channel.VIBER, Channel.TRUCKOFFICE, Channel.CABINET)
"""Каналы уведомлений сотрудникам; webhook — отдельный воркер этапа 7."""


@dataclass(frozen=True, slots=True)
class ChannelQueue:
    """Очередь одного канала."""

    channel: Channel
    run_due_jobs: RunDueJobs


@dataclass
class NotificationWorker:
    """Крутит очереди каналов и таймеров эскалации до остановки, затем закрывает соединения (closers)."""

    queues: tuple[ChannelQueue, ...]
    batch_size: int
    poll_interval_sec: float
    closers: list[Callable[[], Awaitable[None]]] = field(default_factory=list)
    escalations: RunDueJobs | None = None

    async def run(self, stop: asyncio.Event) -> None:
        """Все очереди параллельно; останавливаются по stop (graceful shutdown, AGENTS 9.3)."""
        loops = [self._run_queue(queue.channel.value, queue.run_due_jobs, stop) for queue in self.queues]
        if self.escalations is not None:
            loops.append(self._run_queue("escalation", self.escalations, stop))
        try:
            await asyncio.gather(*loops)
        finally:
            for close in self.closers:
                await close()

    async def _run_queue(self, name: str, run_due_jobs: RunDueJobs, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                taken = await run_due_jobs.execute(self.batch_size)
            except Exception:  # сбой БД не останавливает очередь: следующий круг через паузу
                logger.exception("notification_queue_failed", queue=name)
                taken = 0
            if taken == 0:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=self.poll_interval_sec)


def build_channel_queues(parts: NotificationParts) -> tuple[ChannelQueue, ...]:
    """Очередь на каждый канал с общими обработчиками."""
    handlers = build_notification_handlers(parts)
    return tuple(
        ChannelQueue(channel, RunDueJobs(parts.unit_of_work, handlers, parts.clock, {"channel": channel.value}))
        for channel in NOTIFICATION_CHANNELS
    )


def build_notification_worker(
    settings: Settings, ingestion: IngestionSettings, security: SecuritySettings, channel_settings: ChannelSettings
) -> NotificationWorker:
    """Воркер с подключением к PostgreSQL и клиентами настроенных каналов."""
    engine = build_engine(settings.database_url)
    client = http_client(channel_settings.timeout_sec)
    worker_id = f"{socket.gethostname()}:{os.getpid()}:notifier"
    lease = timedelta(seconds=ingestion.job_lease_sec)
    parts = NotificationParts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, worker_id, lease),
        channels=build_channels(channel_settings, client),
        parameters=SqlNotificationParameters(engine, ingestion.parameters_cache_ttl_sec),
        tokens=HmacTokenHasher(security.hash_key),
        clock=SystemClock(),
        reaction_url_base=security.reaction_url_base,
    )
    logger.info("notification_channels_configured", channels=sorted(channel.value for channel in parts.channels))
    queues = build_channel_queues(parts)
    escalations = RunDueJobs(
        parts.unit_of_work, build_escalation_handlers(parts.unit_of_work, parts.clock), parts.clock
    )
    closers: list[Callable[[], Awaitable[None]]] = [client.aclose, engine.dispose]
    return NotificationWorker(queues, ingestion.jobs_batch_size, ingestion.jobs_poll_interval_sec, closers, escalations)
