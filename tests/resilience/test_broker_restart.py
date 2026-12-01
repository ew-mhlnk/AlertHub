"""Рестарт брокера во время приёма (AGENTS 4, п. 30): соединения рвутся, воркер переподключается,
невзятые и неподтверждённые сообщения приходят заново — и всё обрабатывается ровно один раз, без DLQ.

Рестарт имитируется закрытием всех соединений тестового vhost через management API: клиенты видят то же,
что при перезапуске узла, а общий для `make up` брокер не останавливается.
"""

import asyncio

import asyncpg

from helpers.ingestion_stack import IngestionStack
from helpers.resilience import drop_broker_connections, failure_counts, start_scenario, wait_processed_once

DROPS = 3
"""Меньше x-delivery-limit (5): каждый обрыв возвращает неподтверждённые сообщения с попыткой +1."""


async def test_broker_connections_dropped_three_times_lose_and_double_nothing(
    stack: IngestionStack, app: asyncpg.Connection
) -> None:
    before = await failure_counts(app)
    plan = await start_scenario(stack.pft_url, count=1000)
    dropped = 0
    for _attempt in range(DROPS):
        dropped += await drop_broker_connections()
        await asyncio.sleep(2)

    assert dropped >= DROPS
    await wait_processed_once(app, plan, before)
