"""Сбои для тестов отказов (AGENTS 4, п. 30): недоступная БД, обрыв соединений брокера, зависший и пустой Redis.

Сбои устраиваются только на тестовых ресурсах: база alerthub_test, vhost alerthub_test, база Redis 15
(CLIENT PAUSE и тот — на время теста — касается всего Redis, но рабочий стенд `make up` переживает его как раз так,
как проверяет тест). Ниже — сценарий приёмки этапа 1 из заглушки PFT и ожидание «всё обработано ровно один раз».
"""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import asyncpg
import httpx
import pytest
from redis.asyncio import Redis

from helpers.database import TEST_DATABASE, MigratedDatabase
from helpers.ingestion_stack import RABBITMQ_MANAGEMENT_URL, RABBITMQ_URL, REDIS_URL, TEST_VHOST

PROCESSING_TIMEOUT_SEC = 120.0


async def start_scenario(pft_url: str, count: int, duplicate: int = 10) -> dict[str, Any]:
    """Сценарий приёмки этапа 1 у заглушки PFT: count сообщений, 20 пропусков, duplicate дублей."""
    async with httpx.AsyncClient(base_url=pft_url, timeout=60) as client:
        response = await client.post("/scenarios/acceptance", json={"count": count, "skip": 20, "duplicate": duplicate})
        response.raise_for_status()
        plan: dict[str, Any] = response.json()
        return plan


async def failure_counts(app: asyncpg.Connection) -> tuple[int, int]:
    """Сколько сейчас записей в DLQ и упавших задач: база общая на сессию, считаем прирост за тест."""
    dlq: int = await app.fetchval("SELECT count(*) FROM dlq_messages")
    failed: int = await app.fetchval("SELECT count(*) FROM scheduled_jobs WHERE status = 'failed'")
    return dlq, failed


async def wait_processed_once(app: asyncpg.Connection, plan: dict[str, Any], before: tuple[int, int]) -> None:
    """Ждёт, пока все сообщения сценария записаны в processed_messages и дозапросы пропусков завершены.

    Потом проверяет главное для отказов: ровно один раз, ни одного нового сообщения в DLQ и ни одной упавшей задачи
    (before — failure_counts до сбоя).
    """
    message_ids = [UUID(message_id) for message_id in plan["message_ids"]]
    deadline = time.monotonic() + PROCESSING_TIMEOUT_SEC
    processed, open_gaps = 0, 0
    while time.monotonic() < deadline:
        processed = await app.fetchval(
            "SELECT count(*) FROM processed_messages WHERE message_id = ANY($1::uuid[])", message_ids
        )
        open_gaps = await app.fetchval(
            "SELECT count(*) FROM scheduled_jobs WHERE kind = 'gap_recovery' AND status IN ('pending', 'running') "
            "AND arguments->>'unit_id' = $1",
            plan["unit_id"],
        )
        if processed == len(message_ids) and open_gaps == 0:
            break
        await asyncio.sleep(0.5)
    else:
        pytest.fail(
            f"За {PROCESSING_TIMEOUT_SEC} с обработано {processed} из {len(message_ids)}, дозапросов {open_gaps}"
        )
    last_seq = await app.fetchval("SELECT last_seq FROM unit_sequences WHERE unit_id = $1", plan["unit_id"])
    assert last_seq == len(message_ids)
    assert await failure_counts(app) == before


@asynccontextmanager
async def database_outage(database: MigratedDatabase, keep: asyncpg.Connection) -> AsyncIterator[None]:
    """БД недоступна приложению: новые соединения к alerthub_test запрещены, открытые соединения alerthub_app разорваны.

    keep — соединение самого теста, его не трогаем (через него тест потом проверяет результат).
    """
    admin = await asyncpg.connect(database.admin_url)
    try:
        await admin.execute(f"ALTER DATABASE {TEST_DATABASE} WITH ALLOW_CONNECTIONS false")
        await admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = $1 AND usename = 'alerthub_app' AND pid <> $2",
            TEST_DATABASE,
            keep.get_server_pid(),
        )
        yield
    finally:
        await admin.execute(f"ALTER DATABASE {TEST_DATABASE} WITH ALLOW_CONNECTIONS true")
        await admin.close()


async def drop_broker_connections() -> int:
    """Закрывает все соединения клиентов в тестовом vhost — так клиенты видят рестарт брокера. Возвращает их число."""
    parts = urlsplit(RABBITMQ_URL)
    auth = (parts.username or "", parts.password or "")
    async with httpx.AsyncClient(base_url=RABBITMQ_MANAGEMENT_URL, auth=auth, timeout=10) as management:
        response = await management.get(f"/api/vhosts/{TEST_VHOST}/connections")
        response.raise_for_status()
        names = [connection["name"] for connection in response.json()]
        for name in names:
            await management.delete(f"/api/connections/{name}", headers={"X-Reason": "resilience test"})
    return len(names)


async def redis_hang(seconds: float) -> None:
    """Redis перестаёт отвечать на seconds секунд (CLIENT PAUSE): команды клиентов ждут дольше их таймаута."""
    redis = Redis.from_url(REDIS_URL)
    try:
        await redis.execute_command("CLIENT", "PAUSE", int(seconds * 1000), "ALL")
    finally:
        await redis.aclose()


async def redis_lose_data() -> None:
    """Redis «перезапустился пустым»: тестовая база очищена."""
    redis = Redis.from_url(REDIS_URL)
    try:
        await redis.flushdb()
    finally:
        await redis.aclose()
