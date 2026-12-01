"""Сборка воркера приёма данных PFT и TMS из реальных адаптеров (этап 1: ТЗ 5.2–5.4; этап 2: 5.7, правила).

Тот же сборщик используют интеграционные тесты, поэтому проверяется ровно то, что работает в Docker Compose.
"""

import asyncio
import contextlib
import os
import socket
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import timedelta

import httpx
import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.broker.dead_letters import dead_letter_target
from alert_hub.adapters.broker.queue_consumer import ConsumerLimits, QueueConsumer, QueueTarget, telemetry_target
from alert_hub.adapters.broker.topology import PFT_HEARTBEAT_QUEUE, PFT_TELEMETRY_QUEUE, TMS_EVENTS_QUEUE
from alert_hub.adapters.cache.client import build_redis
from alert_hub.adapters.cache.last_seen import RedisLastSeenCache
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.health import DatabaseProbe
from alert_hub.adapters.db.liveness_parameters import SqlLivenessParameters
from alert_hub.adapters.db.parameters import SqlIngestionParameters
from alert_hub.adapters.db.retention import SqlRetention
from alert_hub.adapters.db.rules_parameters import SqlRulesParameters
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.heartbeat_parser import JsonSchemaHeartbeatParser
from alert_hub.adapters.pft.rest_client import HttpPftClient, build_http_client
from alert_hub.adapters.pft.telemetry_parser import JsonSchemaTelemetryParser
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.adapters.tms.contract import TmsContract
from alert_hub.adapters.tms.event_parser import JsonSchemaTripEventParser
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.use_cases.ensure_periodic_jobs import EnsurePeriodicJobs
from alert_hub.application.use_cases.run_due_jobs import JobHandler, RunDueJobs, handler_key
from alert_hub.application.use_cases.run_retention import RunRetention
from alert_hub.config import DocumentsSettings, IngestionSettings, SecuritySettings, Settings
from alert_hub.workers.documents_wiring import build_documents_handlers
from alert_hub.workers.ingestion_handlers import (
    IngestionParts,
    build_handlers,
    build_process_telemetry,
    build_process_trip_event,
)
from alert_hub.workers.liveness_wiring import LivenessParts, LivenessServices, build_liveness_services
from alert_hub.workers.rules_wiring import RulesServices, build_rules_services
from alert_hub.workers.webhook_wiring import build_webhook_handlers

logger = structlog.get_logger(__name__)


@dataclass
class IngestionWorker:
    """Части воркера: consumers (pft.telemetry, tms.events), исполнитель задач и то, что нужно закрыть при остановке."""

    consumers: tuple[QueueConsumer, ...]
    run_due_jobs: RunDueJobs
    ensure_periodic_jobs: EnsurePeriodicJobs
    settings: IngestionSettings
    closers: list[Callable[[], Awaitable[None]]] = field(default_factory=list)
    startup: tuple[Callable[[], Awaitable[None]], ...] = ()

    async def run(self, stop: asyncio.Event) -> None:
        """Ставит периодические задачи и работает до stop, затем закрывает соединения (AGENTS 9.3).

        startup — шаги при старте: например, отметка начала наблюдения за heartbeat PFT (AGENTS 4, п. 25).
        """
        try:
            for step in self.startup:
                await step()
            await self.ensure_periodic_jobs.execute()
            # TaskGroup: если один цикл упал, остальные отменяются и ошибка выходит наружу — процесс завершится
            # и будет перезапущен, а не останется наполовину живым с закрытыми клиентами.
            async with asyncio.TaskGroup() as group:
                for consumer in self.consumers:
                    group.create_task(consumer.run(stop))
                group.create_task(self._run_jobs(stop))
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
    settings: Settings, ingestion: IngestionSettings, security: SecuritySettings, documents: DocumentsSettings
) -> IngestionWorker:
    """Воркер с подключениями к PostgreSQL, Redis, RabbitMQ, PFT и TmsBridge.

    security — ключ HMAC табельных номеров (5.9); documents — адрес эндпоинта документов TmsBridge (этап 6).
    """
    engine = build_engine(settings.database_url)
    redis = build_redis(settings.redis_url)
    http = build_http_client(ingestion.pft_base_url, ingestion.pft_timeout_sec)
    parts = _build_parts(engine, redis, http, ingestion)
    tokens = HmacTokenHasher(security.hash_key)
    services = build_rules_services(parts.unit_of_work, parts.rules_parameters, parts.clock, tokens)
    process_telemetry = build_process_telemetry(parts, services)
    process_trip_event = build_process_trip_event(parts, services)
    liveness = _build_liveness(engine, parts, services, ingestion)
    handlers = _with_liveness(build_handlers(parts, process_telemetry, services, ingestion), liveness)
    documents_parts = build_documents_handlers(engine, _sql_unit_of_work(engine, ingestion), documents, parts.clock)
    webhooks = build_webhook_handlers(_sql_unit_of_work(engine, ingestion), parts.clock)
    handlers.update({**documents_parts.handlers, **webhooks.handlers, **_retention(engine, parts.clock)})
    targets = (
        telemetry_target(PFT_TELEMETRY_QUEUE, process_telemetry.execute),
        telemetry_target(TMS_EVENTS_QUEUE, process_trip_event.execute),
        telemetry_target(PFT_HEARTBEAT_QUEUE, liveness.heartbeat.execute),
        dead_letter_target(services.reject.execute),
    )
    return IngestionWorker(
        consumers=_consumers(settings.rabbitmq_url, targets, ingestion, engine),
        run_due_jobs=RunDueJobs(parts.unit_of_work, handlers, parts.clock),
        ensure_periodic_jobs=EnsurePeriodicJobs(parts.unit_of_work, parts.clock),
        settings=ingestion,
        closers=[http.aclose, documents_parts.close, webhooks.close, redis.aclose, engine.dispose],
        startup=(liveness.start.execute, documents_parts.ensure_daily),
    )


def _consumers(
    rabbitmq_url: str, targets: tuple[QueueTarget, ...], ingestion: IngestionSettings, engine: AsyncEngine
) -> tuple[QueueConsumer, ...]:
    # Проверка БД общая: при её сбое все consumers ставят выборку на паузу, а не тратят попытки (AGENTS 11.3).
    database = DatabaseProbe(engine)
    limits = ConsumerLimits(ingestion.consumer_prefetch, ingestion.consumer_lanes)
    return tuple(QueueConsumer(rabbitmq_url, target, limits, database) for target in targets)


def _retention(engine: AsyncEngine, clock: Clock) -> dict[str, JobHandler]:
    # Сроки хранения (AGENTS 4, п. 23): партиции журналов и ключи идемпотентности, раз в сутки.
    return {handler_key(JobKind.RETENTION): RunRetention(SqlRetention(engine), clock)}


def _with_liveness(handlers: Mapping[str, JobHandler], liveness: LivenessServices) -> dict[str, JobHandler]:
    # Проверка молчания и снятие режима обслуживания по сроку — задачи того же исполнителя scheduled_jobs.
    return {
        **handlers,
        handler_key(JobKind.LIVENESS_CHECK): liveness.check,
        handler_key(JobKind.MAINTENANCE_EXPIRY): liveness.expire_maintenance,
    }


def _build_liveness(
    engine: AsyncEngine, parts: IngestionParts, services: RulesServices, ingestion: IngestionSettings
) -> LivenessServices:
    # Контроль молчания (этап 5) работает в той же транзакции и с теми же получателями, что и правила.
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    lease = timedelta(seconds=ingestion.job_lease_sec)
    return build_liveness_services(
        LivenessParts(
            unit_of_work=lambda: SqlIngestionUnitOfWork(engine, worker_id, lease),
            maintenance_unit_of_work=lambda: SqlIngestionUnitOfWork(engine, worker_id, lease),
            parameters=SqlLivenessParameters(engine, ingestion.parameters_cache_ttl_sec),
            heartbeat_parser=JsonSchemaHeartbeatParser(PftContract(ingestion.contracts_dir)),
            last_seen_cache=parts.last_seen_cache,
            clock=parts.clock,
            reject=services.reject,
        )
    )


def _sql_unit_of_work(engine: AsyncEngine, ingestion: IngestionSettings) -> Callable[[], SqlIngestionUnitOfWork]:
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    lease = timedelta(seconds=ingestion.job_lease_sec)
    return lambda: SqlIngestionUnitOfWork(engine, worker_id, lease)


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
