"""Стенд для интеграционных тестов этапа 1: настоящие RabbitMQ, Redis, PostgreSQL и заглушка PFT.

RabbitMQ — отдельный vhost alerthub_test, Redis — отдельная база 15: тесты не мешают запущенному `make up`.
Воркер собирается тем же build_ingestion_worker, что и в Docker Compose.
"""

import asyncio
import os
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

import httpx
import uvicorn
from redis.asyncio import Redis

from alert_hub.adapters.broker.declare_topology import declare_topology
from alert_hub.config import DocumentsSettings, IngestionSettings, SecuritySettings, Settings
from alert_hub.workers.ingestion import IngestionWorker, build_ingestion_worker
from helpers.contracts import CONTRACTS_DIR
from helpers.database import MigratedDatabase
from helpers.documents_bridge import DocumentsBridge, running_documents_bridge

TEST_VHOST = "alerthub_test"
TEST_SECURITY = SecuritySettings(hash_key="test-hash-key", reaction_url_base="http://console.test/r/")
RABBITMQ_URL = os.environ.get("ALERTHUB_TEST_RABBITMQ_URL", "amqp://alerthub:alerthub-rabbit-local@localhost:25672/")
RABBITMQ_MANAGEMENT_URL = os.environ.get("ALERTHUB_TEST_RABBITMQ_MANAGEMENT_URL", "http://localhost:15672")
REDIS_URL = os.environ.get("ALERTHUB_TEST_REDIS_URL", "redis://localhost:26379/15")
PARAMETERS_CACHE_TTL_SEC = float(os.environ.get("ALERTHUB_TEST_PARAMETERS_CACHE_TTL_SEC", "0"))
"""Тесты правят справочник и ждут эффекта сразу, поэтому кэш выключен; нагрузочный включает его, как в production."""


@dataclass(frozen=True)
class IngestionStack:
    """Адреса поднятого стенда."""

    rabbitmq_url: str
    pft_url: str
    documents: DocumentsBridge


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


async def recreate_vhost() -> str:
    """Пересоздаёт vhost alerthub_test через management API и возвращает AMQP-адрес в нём."""
    parts = urlsplit(RABBITMQ_URL)
    auth = (parts.username or "", parts.password or "")
    async with httpx.AsyncClient(base_url=RABBITMQ_MANAGEMENT_URL, auth=auth, timeout=10) as management:
        await management.delete(f"/api/vhosts/{TEST_VHOST}")
        (await management.put(f"/api/vhosts/{TEST_VHOST}")).raise_for_status()
        permissions = {"configure": ".*", "write": ".*", "read": ".*"}
        (await management.put(f"/api/permissions/{TEST_VHOST}/{auth[0]}", json=permissions)).raise_for_status()
    return f"{parts.scheme}://{parts.netloc}/{quote(TEST_VHOST)}"


async def clear_redis() -> None:
    """Очищает тестовую базу Redis."""
    redis = Redis.from_url(REDIS_URL)
    try:
        await redis.flushdb()
    finally:
        await redis.aclose()


@asynccontextmanager
async def running_pft_mock(rabbitmq_url: str, heartbeat_interval_sec: float = 3600) -> AsyncIterator[str]:
    """Запускает заглушку PFT (uvicorn) на свободном порту и возвращает её адрес.

    Показания по таймеру тестам не нужны; heartbeat по умолчанию тоже, частый — для приёмки контроля связи (FR-7).
    """
    os.environ["PFT_MOCK_RABBITMQ_URL"] = rabbitmq_url
    os.environ["PFT_MOCK_READING_INTERVAL_SEC"] = "3600"
    os.environ["PFT_MOCK_HEARTBEAT_INTERVAL_SEC"] = str(heartbeat_interval_sec)
    from pft_mock.app import app as pft_app  # импорт после настройки окружения: заглушка читает его при старте

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(pft_app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    for _attempt in range(200):
        if server.started:
            break
        await asyncio.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await task


def build_test_worker(
    database: MigratedDatabase, rabbitmq_url: str, pft_url: str, documents_url: str
) -> IngestionWorker:
    """Воркер приёма данных с быстрым опросом задач и сбросом LastSeen раз в секунду.

    documents_url — тестовый эндпоинт документов TmsBridge (этап 6, helpers/documents_bridge.py).
    """
    settings = Settings(
        database_url=database.app_url.replace("postgresql://", "postgresql+asyncpg://"),
        rabbitmq_url=rabbitmq_url,
        redis_url=REDIS_URL,
    )
    ingestion = IngestionSettings(
        pft_base_url=pft_url,
        contracts_dir=CONTRACTS_DIR,
        jobs_poll_interval_sec=0.1,
        last_seen_flush_interval_sec=1.0,
        parameters_cache_ttl_sec=PARAMETERS_CACHE_TTL_SEC,
    )
    documents = DocumentsSettings(
        tms_bridge_url=documents_url, contracts_dir=CONTRACTS_DIR, timeout_sec=3.0, parameters_cache_ttl_sec=0.0
    )
    return build_ingestion_worker(settings, ingestion, TEST_SECURITY, documents)


@asynccontextmanager
async def running_ingestion(database: MigratedDatabase) -> AsyncIterator[IngestionStack]:
    """Поднимает vhost, топологию, заглушку PFT и воркер; по выходу всё останавливает."""
    rabbitmq_url = await recreate_vhost()
    await clear_redis()
    await declare_topology(rabbitmq_url)
    bridge = DocumentsBridge()
    async with running_pft_mock(rabbitmq_url) as pft_url, running_documents_bridge(bridge) as documents_url:
        stop = asyncio.Event()
        worker = build_test_worker(database, rabbitmq_url, pft_url, documents_url)
        worker_task = asyncio.create_task(worker.run(stop))
        try:
            yield IngestionStack(rabbitmq_url=rabbitmq_url, pft_url=pft_url, documents=bridge)
        finally:
            stop.set()
            await asyncio.wait_for(worker_task, timeout=30)
