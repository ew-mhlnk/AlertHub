"""Сборка воркера приёма данных PFT из реальных адаптеров (этап 1: ТЗ 5.2–5.4).

Тот же сборщик используют интеграционные тесты, поэтому проверяется ровно то, что работает в Docker Compose.
"""

import asyncio
import contextlib
import os
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta

import structlog

from alert_hub.adapters.broker.telemetry_consumer import TelemetryConsumer
from alert_hub.adapters.broker.topology import PFT_TELEMETRY_QUEUE
from alert_hub.adapters.cache.client import build_redis
from alert_hub.adapters.cache.last_seen import RedisLastSeenCache
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.parameters import SqlIngestionParameters
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.rest_client import HttpPftClient, build_http_client
from alert_hub.adapters.pft.telemetry_parser import JsonSchemaTelemetryParser
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.application.use_cases.ensure_periodic_jobs import EnsurePeriodicJobs
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs
from alert_hub.config import IngestionSettings, Settings
from alert_hub.workers.ingestion_handlers import IngestionParts, build_handlers, build_process_telemetry

logger = structlog.get_logger(__name__)


@dataclass
class IngestionWorker:
    """Части воркера: consumer, исполнитель задач и то, что нужно закрыть при остановке."""

    consumer: TelemetryConsumer
    run_due_jobs: RunDueJobs
    ensure_periodic_jobs: EnsurePeriodicJobs
    settings: IngestionSettings
    closers: list[Callable[[], Awaitable[None]]] = field(default_factory=list)

    async def run(self, stop: asyncio.Event) -> None:
        """Ставит периодические задачи и работает до stop, затем закрывает соединения (AGENTS 9.3)."""
        try:
            await self.ensure_periodic_jobs.execute()
            await asyncio.gather(self.consumer.run(stop), self._run_jobs(stop))
        finally:
            for close in self.closers:
                await close()

    async def _run_jobs(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                taken = await self.run_due_jobs.execute(self.settings.jobs_batch_size)
            except Exception:  # сбой БД не должен останавливать воркер: следующий круг через паузу
                logger.exception("jobs_loop_failed")
                taken = 0
            if taken == 0:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=self.settings.jobs_poll_interval_sec)


def build_ingestion_worker(settings: Settings, ingestion: IngestionSettings) -> IngestionWorker:
    """Создаёт воркер с подключениями к PostgreSQL, Redis, RabbitMQ и REST PFT."""
    engine = build_engine(settings.database_url)
    redis = build_redis(settings.redis_url)
    http = build_http_client(ingestion.pft_base_url, ingestion.pft_timeout_sec)
    contract = PftContract(ingestion.contracts_dir)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    lease = timedelta(seconds=ingestion.job_lease_sec)
    parts = IngestionParts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, worker_id, lease),
        parser=JsonSchemaTelemetryParser(contract),
        parameters=SqlIngestionParameters(engine, ingestion.parameters_cache_ttl_sec),
        last_seen_cache=RedisLastSeenCache(redis),
        clock=SystemClock(),
        pft=HttpPftClient(http, contract),
    )
    process_telemetry = build_process_telemetry(parts)
    return IngestionWorker(
        consumer=TelemetryConsumer(
            settings.rabbitmq_url, PFT_TELEMETRY_QUEUE, process_telemetry.execute, ingestion.consumer_prefetch
        ),
        run_due_jobs=RunDueJobs(parts.unit_of_work, build_handlers(parts, process_telemetry, ingestion), parts.clock),
        ensure_periodic_jobs=EnsurePeriodicJobs(parts.unit_of_work, parts.clock),
        settings=ingestion,
        closers=[http.aclose, redis.aclose, engine.dispose],
    )
