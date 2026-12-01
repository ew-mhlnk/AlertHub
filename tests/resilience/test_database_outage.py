"""БД недоступна во время приёма (AGENTS 4, п. 30; 11.3): ни одного сообщения в DLQ, ничего не потеряно и не задвоено.

По AGENTS сбой длится 2 минуты: `ALERTHUB_TEST_DB_OUTAGE_SEC=120`. В обычном прогоне — 20 с, этого хватает,
чтобы сообщения прошли больше попыток x-delivery-limit, чем разрешено, если бы consumer тратил их на сбой БД.
"""

import asyncio
import os

import asyncpg

from helpers.database import MigratedDatabase
from helpers.ingestion_stack import IngestionStack
from helpers.resilience import database_outage, failure_counts, start_scenario, wait_processed_once

OUTAGE_SEC = float(os.environ.get("ALERTHUB_TEST_DB_OUTAGE_SEC", "20"))


async def test_database_outage_sends_nothing_to_dlq_and_loses_nothing(
    test_database: MigratedDatabase, stack: IngestionStack, app: asyncpg.Connection
) -> None:
    before = await failure_counts(app)
    # Сначала воркер должен заработать: сбой БД при старте процесса — другой случай (процесс упадёт и перезапустится).
    await wait_processed_once(app, await start_scenario(stack.pft_url, count=30, duplicate=0), before)
    async with database_outage(test_database, keep=app):
        plan = await start_scenario(stack.pft_url, count=300)
        await asyncio.sleep(OUTAGE_SEC)

    await wait_processed_once(app, plan, before)
