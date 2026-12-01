"""Точка входа API: uvicorn alert_hub.api.main:app. Здесь собираются реальные адаптеры."""

import os
from dataclasses import replace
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
from alert_hub.adapters.db.admin_unit_of_work import SqlAdminUnitOfWork
from alert_hub.adapters.db.alert_queries import SqlAlertQueries
from alert_hub.adapters.db.api_clients import SqlApiClients
from alert_hub.adapters.db.api_parameters import SqlApiParameters
from alert_hub.adapters.db.documents_parameters import SqlDocumentsParameters
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.health import DatabaseProbe
from alert_hub.adapters.db.idempotency_keys import SqlIdempotencyStore
from alert_hub.adapters.db.metrics import SqlMetrics
from alert_hub.adapters.db.pft_heartbeat_health import PftHeartbeatProbe
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.directories.json_schemas import JsonSchemaDirectories
from alert_hub.adapters.documents.tms_bridge import TmsBridgeDocuments, build_documents_client, load_documents_validator
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.security.jwks_cache import JwksCache
from alert_hub.adapters.security.oidc_verifier import OidcExpectations, OidcTokenVerifier
from alert_hub.adapters.security.secret_cipher import AesGcmSecretCipher
from alert_hub.adapters.security.webhook_url_guard import DnsWebhookUrlGuard
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.api.app import ShutdownHook, create_app
from alert_hub.api.metrics_service import MetricsService
from alert_hub.api.services import AdminPorts, ApiGuards, ApiPorts, ApiServices, MessengerSecrets, build_api_services
from alert_hub.application.use_cases.check_readiness import InformationalProbe
from alert_hub.application.use_cases.check_trip_documents import CheckTripDocuments
from alert_hub.application.use_cases.collect_metrics import CollectMetrics
from alert_hub.application.use_cases.documents_assembly import DocumentsParts, build_documents_services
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
    probes = (
        DatabaseProbe(engine),
        BrokerProbe(settings.rabbitmq_url, timeout_sec=settings.health_timeout_sec),
        RedisProbe(redis),
        InformationalProbe(PftHeartbeatProbe(engine)),
    )
    check_trip, close_documents = _check_trip(engine, DocumentsSettings.from_environment())
    replayer = RabbitDlqReplayer(settings.rabbitmq_url)
    guards, close_oidc = _guards(engine, redis, OidcSettings.from_environment())
    queues = RabbitQueueMetrics(settings.rabbitmq_url)
    collect = CollectMetrics((SqlMetrics(engine), queues, RedisHeartbeatLog(redis)), settings.health_timeout_sec * 2)
    metrics = MetricsService(collect, os.environ.get("ALERTHUB_METRICS_TOKEN", "").strip() or None)
    return create_app(
        probes=probes,
        health_timeout_sec=settings.health_timeout_sec,
        on_shutdown=(close_documents, close_oidc, replayer.close, queues.close, engine.dispose, redis.aclose),
        services=replace(_services(engine, check_trip, guards, replayer), metrics=metrics),
    )


def _guards(engine: AsyncEngine, redis: Redis, oidc: OidcSettings | None) -> tuple[ApiGuards, ShutdownHook]:
    # Ключи идемпотентности — в PostgreSQL, счётчики лимита — в Redis (AGENTS 4, п. 25).
    http = httpx.AsyncClient(timeout=httpx.Timeout(3.0 if oidc is None else oidc.timeout_sec))
    verifier = None
    if oidc is not None:
        expectations = OidcExpectations(oidc.issuer, oidc.audience, oidc.roles_claim)
        verifier = OidcTokenVerifier(JwksCache(http, oidc.jwks_url), expectations)
    guards = ApiGuards(
        idempotency=SqlIdempotencyStore(engine),
        request_counter=RedisRequestCounter(redis),
        parameters=SqlApiParameters(engine, PARAMETERS_CACHE_TTL_SEC),
        console_tokens=verifier,
    )
    return guards, http.aclose


def _check_trip(engine: AsyncEngine, settings: DocumentsSettings) -> tuple[CheckTripDocuments, ShutdownHook]:
    # Синхронная проверка перед рейсом (FR-20): TmsBridge с таймаутом 3 с (AGENTS 4, п. 9).
    http = build_documents_client(settings.tms_bridge_url, settings.timeout_sec)
    parts = DocumentsParts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        documents=TmsBridgeDocuments(http, load_documents_validator(settings.contracts_dir)),
        parameters=SqlDocumentsParameters(engine, settings.parameters_cache_ttl_sec),
        clock=SystemClock(),
    )
    return build_documents_services(parts).check, http.aclose


def _admin_ports(engine: AsyncEngine, replayer: RabbitDlqReplayer) -> AdminPorts:
    # Без ключей шифрования (ALERTHUB_WEBHOOK_KEYS) подписки webhooks выключены, остальное админ-API работает.
    schemas = JsonSchemaDirectories(DocumentsSettings.from_environment().contracts_dir)
    webhook = WebhookSettings.from_environment()
    if webhook is None:
        return AdminPorts(lambda: SqlAdminUnitOfWork(engine), replayer, directory_schemas=schemas)
    guard = DnsWebhookUrlGuard(webhook.allow_private_networks)
    cipher = AesGcmSecretCipher(webhook.keys)
    return AdminPorts(lambda: SqlAdminUnitOfWork(engine), replayer, cipher, guard, schemas)


def _services(
    engine: AsyncEngine, check_trip: CheckTripDocuments, guards: ApiGuards, replayer: RabbitDlqReplayer
) -> ApiServices:
    security = SecuritySettings.from_environment()
    channels = ChannelSettings.from_environment()
    ports = ApiPorts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        api_clients=SqlApiClients(engine),
        tokens=HmacTokenHasher(security.hash_key),
        clock=SystemClock(),
        maintenance_unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        alert_queries=SqlAlertQueries(engine),
        events_unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        check_trip=check_trip,
        admin=_admin_ports(engine, replayer),
    )
    messengers = MessengerSecrets(
        telegram_secret_token=None if channels.telegram is None else channels.telegram.webhook_secret,
        viber_auth_token=None if channels.viber is None else channels.viber.token,
    )
    return build_api_services(ports, messengers, guards)


app = build_app()
