"""Сборка воркера приёма данных PFT и TMS из реальных адаптеров (этап 1: ТЗ 5.2–5.4; этап 2: 5.7, правила).

Тот же сборщик используют интеграционные тесты, поэтому проверяется ровно то, что работает в Docker Compose.
"""

import asyncio
import contextlib
import os
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta

import httpx
import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.broker.telemetry_consumer import TelemetryConsumer
from alert_hub.adapters.broker.topology import PFT_TELEMETRY_QUEUE, TMS_EVENTS_QUEUE
from alert_hub.adapters.cache.client import build_redis
from alert_hub.adapters.cache.last_seen import RedisLastSeenCache
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.parameters import SqlIngestionParameters
from alert_hub.adapters.db.rules_parameters import SqlRulesParameters
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.rest_client import HttpPftClient, build_http_client
from alert_hub.adapters.pft.telemetry_parser import JsonSchemaTelemetryParser
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.adapters.tms.contract import TmsContract
from alert_hub.adapters.tms.event_parser import JsonSchemaTripEventParser
from alert_hub.application.use_cases.ensure_periodic_jobs import EnsurePeriodicJobs
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs
from alert_hub.config import IngestionSettings, SecuritySettings, Settings
from alert_hub.workers.ingestion_handlers import (
    IngestionParts,
    build_handlers,
    build_process_telemetry,
    build_process_trip_event,
)
from alert_hub.workers.rules_wiring import build_rules_services

logger = structlog.get_logger(__name__)


@dataclass
class IngestionWorker:
    """Части воркера: consumers (pft.telemetry, tms.events), исполнитель задач и то, что нужно закрыть при остановке."""

    consumers: tuple[TelemetryConsumer, ...]
    run_due_jobs: RunDueJobs
    ensure_periodic_jobs: EnsurePeriodicJobs
    settings: IngestionSettings
    closers: list[Callable[[], Awaitable[None]]] = field(default_factory=list)

    async def run(self, stop: asyncio.Event) -> None:
        """Ставит периодические задачи и работает до stop, затем закрывает соединения (AGENTS 9.3)."""
        try:
            await self.ensure_periodic_jobs.execute()
            await asyncio.gather(*(consumer.run(stop) for consumer in self.consumers), self._run_jobs(stop))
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


def build_ingestion_worker(
    settings: Settings, ingestion: IngestionSettings, security: SecuritySettings
) -> IngestionWorker:
    """Создаёт воркер с подключениями к PostgreSQL, Redis, RabbitMQ и REST PFT.

    security — ключ HMAC для карточек сотрудников из снимка рейса (5.9).
    """
    engine = build_engine(settings.database_url)
    redis = build_redis(settings.redis_url)
    http = build_http_client(ingestion.pft_base_url, ingestion.pft_timeout_sec)
    parts = _build_parts(engine, redis, http, ingestion)
    services = build_rules_services(
        parts.unit_of_work, parts.rules_parameters, parts.clock, HmacTokenHasher(security.hash_key)
    )
    process_telemetry = build_process_telemetry(parts, services)
    process_trip_event = build_process_trip_event(parts, services)
    handlers = build_handlers(parts, process_telemetry, services, ingestion)
    rabbitmq_url, prefetch = settings.rabbitmq_url, ingestion.consumer_prefetch
    return IngestionWorker(
        consumers=(
            TelemetryConsumer(rabbitmq_url, PFT_TELEMETRY_QUEUE, process_telemetry.execute, prefetch),
            TelemetryConsumer(rabbitmq_url, TMS_EVENTS_QUEUE, process_trip_event.execute, prefetch),
        ),
        run_due_jobs=RunDueJobs(parts.unit_of_work, handlers, parts.clock),
        ensure_periodic_jobs=EnsurePeriodicJobs(parts.unit_of_work, parts.clock),
        settings=ingestion,
        closers=[http.aclose, redis.aclose, engine.dispose],
    )


def _build_parts(
    engine: AsyncEngine, redis: Redis, http: httpx.AsyncClient, ingestion: IngestionSettings
) -> IngestionParts:
    contract = PftContract(ingestion.contracts_dir)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    lease = timedelta(seconds=ingestion.job_lease_sec)
    return IngestionParts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, worker_id, lease),
        parser=JsonSchemaTelemetryParser(contract),
        parameters=SqlIngestionParameters(engine, ingestion.parameters_cache_ttl_sec),
        last_seen_cache=RedisLastSeenCache(redis),
        clock=SystemClock(),
        pft=HttpPftClient(http, contract),
        rules_parameters=SqlRulesParameters(engine, ingestion.parameters_cache_ttl_sec),
        trip_event_parser=JsonSchemaTripEventParser(TmsContract(ingestion.contracts_dir)),
    )
