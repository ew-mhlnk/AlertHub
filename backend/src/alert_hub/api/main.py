"""Точка входа API: uvicorn alert_hub.api.main:app. Здесь собираются реальные адаптеры."""

from collections.abc import Awaitable, Callable
from datetime import timedelta

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.broker.health import BrokerProbe
from alert_hub.adapters.cache.client import build_redis
from alert_hub.adapters.cache.health import RedisProbe
from alert_hub.adapters.db.api_clients import SqlApiClients
from alert_hub.adapters.db.documents_parameters import SqlDocumentsParameters
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.health import DatabaseProbe
from alert_hub.adapters.db.pft_heartbeat_health import PftHeartbeatProbe
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.documents.tms_bridge import TmsBridgeDocuments, build_documents_client, load_documents_validator
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.api.app import create_app
from alert_hub.api.services import ApiPorts, ApiServices, MessengerSecrets, build_api_services
from alert_hub.application.use_cases.check_readiness import InformationalProbe
from alert_hub.application.use_cases.check_trip_documents import CheckTripDocuments
from alert_hub.application.use_cases.documents_assembly import DocumentsParts, build_documents_services
from alert_hub.config import DocumentsSettings, SecuritySettings, Settings
from alert_hub.config_channels import ChannelSettings

API_WORKER_ID = "api"
API_JOB_LEASE = timedelta(minutes=10)
"""API задачи не берёт, только ставит (переназначение): аренда не используется, но порт её требует."""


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
    return create_app(
        probes=probes,
        health_timeout_sec=settings.health_timeout_sec,
        on_shutdown=(close_documents, engine.dispose, redis.aclose),
        services=_services(engine, check_trip),
    )


def _check_trip(
    engine: AsyncEngine, settings: DocumentsSettings
) -> tuple[CheckTripDocuments, Callable[[], Awaitable[None]]]:
    # Синхронная проверка перед рейсом (FR-20): TmsBridge с таймаутом 3 с (AGENTS 4, п. 9).
    http = build_documents_client(settings.tms_bridge_url, settings.timeout_sec)
    parts = DocumentsParts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        documents=TmsBridgeDocuments(http, load_documents_validator(settings.contracts_dir)),
        parameters=SqlDocumentsParameters(engine, settings.parameters_cache_ttl_sec),
        clock=SystemClock(),
    )
    return build_documents_services(parts).check, http.aclose


def _services(engine: AsyncEngine, check_trip: CheckTripDocuments) -> ApiServices:
    security = SecuritySettings.from_environment()
    channels = ChannelSettings.from_environment()
    ports = ApiPorts(
        unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        api_clients=SqlApiClients(engine),
        tokens=HmacTokenHasher(security.hash_key),
        clock=SystemClock(),
        maintenance_unit_of_work=lambda: SqlIngestionUnitOfWork(engine, API_WORKER_ID, API_JOB_LEASE),
        check_trip=check_trip,
    )
    messengers = MessengerSecrets(
        telegram_secret_token=None if channels.telegram is None else channels.telegram.webhook_secret,
        viber_auth_token=None if channels.viber is None else channels.viber.token,
    )
    return build_api_services(ports, messengers)


app = build_app()
