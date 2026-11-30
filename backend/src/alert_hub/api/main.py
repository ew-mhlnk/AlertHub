"""Точка входа API: uvicorn alert_hub.api.main:app. Здесь собираются реальные адаптеры."""

from fastapi import FastAPI

from alert_hub.adapters.broker.health import BrokerProbe
from alert_hub.adapters.cache.client import build_redis
from alert_hub.adapters.cache.health import RedisProbe
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.health import DatabaseProbe
from alert_hub.adapters.observability.logging import configure_logging
from alert_hub.api.app import create_app
from alert_hub.config import Settings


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
    )
    return create_app(
        probes=probes,
        health_timeout_sec=settings.health_timeout_sec,
        on_shutdown=(engine.dispose, redis.aclose),
    )


app = build_app()
