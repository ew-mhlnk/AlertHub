"""Потеря Redis во время приёма (AGENTS 4, пп. 25, 30): Redis завис дольше таймаута клиента, потом вернулся пустым.

Redis — только кэш: сообщения обрабатываются ровно один раз и без DLQ, а LastSeen в PostgreSQL снова
обновляется, как только Redis отвечает (docs/runbooks/redis-lost.md).
"""

import asyncio
import time

import asyncpg
import pytest

from helpers.ingestion_stack import IngestionStack
from helpers.resilience import failure_counts, redis_hang, redis_lose_data, start_scenario, wait_processed_once

HANG_SEC = 6.0


async def _last_seen_flushed(app: asyncpg.Connection, unit_id: str) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if await app.fetchval("SELECT count(*) FROM last_seen WHERE unit_id = $1", unit_id):
            return
        await asyncio.sleep(0.5)
    pytest.fail("LastSeen не записан в PostgreSQL после возврата Redis")


async def test_hung_then_empty_redis_loses_and_doubles_nothing(stack: IngestionStack, app: asyncpg.Connection) -> None:
    before = await failure_counts(app)
    await redis_hang(HANG_SEC)
    during = await start_scenario(stack.pft_url, count=300)
    await asyncio.sleep(HANG_SEC)
    await redis_lose_data()
    after = await start_scenario(stack.pft_url, count=100)

    await wait_processed_once(app, during, before)
    await wait_processed_once(app, after, before)
    await _last_seen_flushed(app, after["unit_id"])
