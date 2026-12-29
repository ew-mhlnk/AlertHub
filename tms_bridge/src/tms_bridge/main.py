"""Точка входа: uvicorn tms_bridge.main:create_app --factory. Собирает зависимости и запускает рабочий цикл."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from tms_bridge.api import build_router
from tms_bridge.oracle_source import OracleTms, create_oracle_pool
from tms_bridge.settings import Settings
from tms_bridge.status import BridgeStatus
from tms_bridge.worker import BridgeWorker


def configure_logging(level: str) -> None:
    """JSON-логи с временем UTC. Снимки рейсов в логи не пишутся: в них есть личные данные (AGENTS 9.4)."""
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level.upper()]),
    )


def create_app() -> FastAPI:
    """Приложение с настройками из окружения."""
    settings = Settings.from_environment()
    configure_logging(settings.log_level)
    status = BridgeStatus(settings.sync.full_sync_sec)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool = create_oracle_pool(settings.oracle)
        source = OracleTms(pool, settings.oracle)
        app.include_router(build_router(source, status))
        worker = asyncio.create_task(BridgeWorker(settings, source, status).run())
        try:
            yield
        finally:
            worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await worker
            await pool.close(force=True)

    return FastAPI(title="TmsBridge", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
