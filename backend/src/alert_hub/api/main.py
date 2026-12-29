"""Точка входа API: uvicorn alert_hub.api.main:app. Здесь собираются реальные адаптеры."""

import os
from dataclasses import dataclass, replace
from datetime import timedelta

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.broker.dlq_replayer import RabbitDlqReplayer
from alert_hub.adapters.broker.health import BrokerProbe
from alert_hub.adapters.broker.queue_metrics import RabbitQueueMetrics
from alert_hub.adapters.cache.client import build_redis
from alert_hub.adapters.cache.health import RedisProbe
from alert_hub.adapters.cache.heartbeat_log import RedisHeartbeatLog
from alert_hub.adapters.cache.rate_limiter import RedisRequestCounter
from alert_hub.adapters.channels.registry import build_channels
from alert_hub.adapters.channels.webhook import HttpxWebhookSender
from alert_hub.adapters.db.admin_unit_of_work import SqlAdminUnitOfWork
from alert_hub.adapters.db.alert_queries import SqlAlertQueries
from alert_hub.adapters.db.api_clients import SqlApiClients
from alert_hub.adapters.db.api_parameters import SqlApiParameters
from alert_hub.adapters.db.console_users import SqlConsoleAccess
from alert_hub.adapters.db.documents_parameters import SqlDocumentsParameters
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.health import DatabaseProbe
from alert_hub.adapters.db.idempotency_keys import SqlIdempotencyStore
from alert_hub.adapters.db.metrics import SqlMetrics
from alert_hub.adapters.db.pft_heartbeat_health import PftHeartbeatProbe
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.directories.json_schemas import JsonSchemaDirectories
from alert_hub.adapters.documents.tms_bridge import (
    TYPES_SCHEMA_FILE,
    TmsBridgeDocuments,
    TmsBridgeDocumentTypes,
    build_documents_client,
    load_documents_validator,
)
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.security.jwks_cache import JwksCache
from alert_hub.adapters.security.oidc_verifier import OidcExpectations, OidcTokenVerifier
from alert_hub.adapters.security.sealed_idempotency import SealedIdempotencyStore
from alert_hub.adapters.security.secret_cipher import AesGcmSecretCipher
from alert_hub.adapters.security.webhook_url_guard import DnsWebhookUrlGuard
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.api.app import ShutdownHook, create_app
from alert_hub.api.console_services import ConsolePorts
from alert_hub.api.metrics_service import MetricsService
from alert_hub.api.services import AdminPorts, ApiGuards, ApiPorts, ApiServices, MessengerSecrets, build_api_services
from alert_hub.application.ports.documents import DocumentTypesPort
from alert_hub.application.ports.health import HealthProbe
from alert_hub.application.use_cases.check_readiness import InformationalProbe
from alert_hub.application.use_cases.check_trip_documents import CheckTripDocuments
from alert_hub.application.use_cases.collect_metrics import CollectMetrics
from alert_hub.application.use_cases.documents_assembly import DocumentsParts, build_documents_services
from alert_hub.application.use_cases.webhook_tools import WebhookTestPorts
from alert_hub.config import DocumentsSettings, SecuritySettings, Settings
from alert_hub.config_api import OidcSettings, WebhookSettings
from alert_hub.config_channels import ChannelSettings

API_WORKER_ID = "api"
API_JOB_LEASE = timedelta(minutes=10)
"""API задачи не берёт, только ставит (переназначение): аренда не используется, но порт её требует."""
PARAMETERS_CACHE_TTL_SEC = 30.0


def build_app() -> FastAPI:
    """Читает настройки окружения и собирает приложение с реальными зависимостями."""
    settings = Settings.from_environment()
    configure_logging(settings.log_level)
    engine = build_engine(settings.database_url)
    redis = build_redis(settings.redis_url)
    documents = _documents(engine, DocumentsSettings.from_environment())
    replayer = RabbitDlqReplayer(settings.rabbitmq_url)
    guards, close_oidc = _guards(engine, redis, OidcSettings.from_environment())
    queues = RabbitQueueMetrics(settings.rabbitmq_url)
    collect = CollectMetrics((SqlMetrics(engine), queues, RedisHeartbeatLog(redis)), settings.health_timeout_sec * 2)
    metrics = MetricsService(collect, os.environ.get("ALERTHUB_METRICS_TOKEN", "").strip() or None)
    services, close_console = _services(engine, documents, guards, replayer)
    return create_app(
        probes=_probes(settings, engine, redis),
        health_timeout_sec=settings.health_timeout_sec,
        on_shutdown=(
            documents.close,
            close_oidc,
            close_console,
            replayer.close,
            queues.close,
            engine.dispose,
            redis.aclose,
        ),
        services=replace(services, metrics=metrics),
    )


def _probes(settings: Settings, engine: AsyncEngine, redis: Redis) -> tuple[HealthProbe, ...]:
    return (
        DatabaseProbe(engine),
        BrokerProbe(settings.rabbitmq_url, timeout_sec=settings.health_timeout_sec),
        RedisProbe(redis),
        InformationalProbe(PftHeartbeatProbe(engine)),
    )


def _guards(engine: AsyncEngine, redis: Redis, oidc: OidcSettings | None) -> tuple[ApiGuards, ShutdownHook]:
    # Ключи идемпотентности — в PostgreSQL, счётчики лимита — в Redis (AGENTS 4, п. 25).
    http = httpx.AsyncClient(timeout=httpx.Timeout(3.0 if oidc is None else oidc.timeout_sec))
    verifier = None
    if oidc is not None:
        expectations = OidcExpectations(oidc.issuer, oidc.audience, oidc.roles_claim)
        verifier = OidcTokenVerifier(JwksCache(http, oidc.jwks_url), expectations)
    guards = ApiGuards(
        idempotency=SealedIdempotencyStore(SqlIdempotencyStore(engine), SecuritySettings.from_environment().hash_key),
        request_counter=RedisRequestCounter(redis),
        parameters=SqlApiParameters(engine, PARAMETERS_CACHE_TTL_SEC),
        console_tokens=verifier,
        console_access=SqlConsoleAccess(engine),
    )
    return guards, http.aclose


@dataclass(frozen=True, slots=True)
class _Documents:
    """Всё, что API берёт у TmsBridge через одно соединение: проверка рейса и список типов документов."""

    check_trip: CheckTripDocuments
    types: DocumentTypesPort
    close: ShutdownHook


def _documents(engine: AsyncEngine, settings: DocumentsSettings) -> _Documents:
    # Синхронная проверка перед рейсом (FR-20): TmsBridge с таймаутом 3 с (AGENTS 4, п. 9).
    http = build_documents_client(settings.tms_bridge_url, settings.timeout_sec)
    parts = DocumentsParts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        documents=TmsBridgeDocuments(http, load_documents_validator(settings.contracts_dir)),
        parameters=SqlDocumentsParameters(engine, settings.parameters_cache_ttl_sec),
        clock=SystemClock(),
    )
    types = TmsBridgeDocumentTypes(http, load_documents_validator(settings.contracts_dir, TYPES_SCHEMA_FILE))
    return _Documents(build_documents_services(parts).check, types, http.aclose)


def _admin_ports(engine: AsyncEngine, replayer: RabbitDlqReplayer) -> AdminPorts:
    # Без ключей шифрования (ALERTHUB_WEBHOOK_KEYS) подписки webhooks выключены, остальное админ-API работает.
    schemas = JsonSchemaDirectories(DocumentsSettings.from_environment().contracts_dir)
    webhook = WebhookSettings.from_environment()
    if webhook is None:
        return AdminPorts(lambda: SqlAdminUnitOfWork(engine), replayer, directory_schemas=schemas)
    guard = DnsWebhookUrlGuard(webhook.allow_private_networks)
    cipher = AesGcmSecretCipher(webhook.keys)
    return AdminPorts(lambda: SqlAdminUnitOfWork(engine), replayer, cipher, guard, schemas)


def _console_ports(engine: AsyncEngine) -> tuple[ConsolePorts, ShutdownHook]:
    # Консоль отправляет тестовые сообщения теми же адаптерами каналов, что и воркеры (FR-50).
    channels = ChannelSettings.from_environment()
    http = httpx.AsyncClient(timeout=httpx.Timeout(channels.timeout_sec))
    webhook = WebhookSettings.from_environment()
    sender = HttpxWebhookSender(5.0 if webhook is None else webhook.timeout_sec)
    webhook_test = None
    if webhook is not None:
        webhook_test = WebhookTestPorts(lambda: SqlAdminUnitOfWork(engine), AesGcmSecretCipher(webhook.keys),
                                        DnsWebhookUrlGuard(webhook.allow_private_networks), sender)  # fmt: skip
    bot = os.environ.get("ALERTHUB_TELEGRAM_BOT_USERNAME", "").strip() or None
    ports = ConsolePorts(lambda: SqlAdminUnitOfWork(engine), build_channels(channels, http), bot, webhook_test)

    async def close() -> None:
        await sender.close()
        await http.aclose()

    return ports, close


def _services(
    engine: AsyncEngine, documents: _Documents, guards: ApiGuards, replayer: RabbitDlqReplayer
) -> tuple[ApiServices, ShutdownHook]:
    security = SecuritySettings.from_environment()
    channels = ChannelSettings.from_environment()
    console, close_console = _console_ports(engine)
    ports = ApiPorts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        api_clients=SqlApiClients(engine),
        tokens=HmacTokenHasher(security.hash_key),
        clock=SystemClock(),
        maintenance_unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        alert_queries=SqlAlertQueries(engine),
        events_unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        check_trip=documents.check_trip,
        admin=_admin_ports(engine, replayer),
        console=replace(console, document_types=documents.types),
    )
    messengers = MessengerSecrets(
        telegram_secret_token=None if channels.telegram is None else channels.telegram.webhook_secret,
        viber_auth_token=None if channels.viber is None else channels.viber.token,
    )
    return build_api_services(ports, messengers, guards), close_console


app = build_app()
