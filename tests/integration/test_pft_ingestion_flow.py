"""Приём PFT на настоящих брокере, БД и Redis: DLQ для битых сообщений и обновление LastSeen (5.2, 6.2; NFR-1)."""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import aio_pika
import asyncpg
import pytest

from alert_hub.adapters.broker.topology import DEAD_LETTER_QUEUE, PFT_TELEMETRY_EXCHANGE
from helpers.database import MigratedDatabase
from helpers.ingestion_stack import IngestionStack, running_ingestion


@pytest.fixture
async def stack(test_database: MigratedDatabase) -> AsyncIterator[IngestionStack]:
    """Работающий воркер приёма данных и заглушка PFT."""
    async with running_ingestion(test_database) as running:
        yield running


async def _publish(rabbitmq_url: str, routing_key: str, body: bytes) -> None:
    connection = await aio_pika.connect(rabbitmq_url)
    async with connection:
        channel = await connection.channel(publisher_confirms=True)
        exchange = await channel.get_exchange(PFT_TELEMETRY_EXCHANGE)
        await exchange.publish(aio_pika.Message(body, delivery_mode=aio_pika.DeliveryMode.PERSISTENT), routing_key)


async def _eventually(check: Callable[[], Awaitable[bool]], timeout_sec: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if await check():
            return
        await asyncio.sleep(0.2)
    pytest.fail("Условие не выполнилось вовремя")


def _door_message(unit_id: str, seq: int, recorded_at: datetime) -> bytes:
    stamp = recorded_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return json.dumps(
        {
            "schema_version": "1.0",
            "message_id": str(uuid4()),
            "unit_id": unit_id,
            "seq": seq,
            "recorded_at": stamp,
            "received_at": stamp,
            "lat": 53.9,
            "lon": 27.5,
            "payload": {"sensor": "door1", "state": "open", "previous_state": "closed"},
        }
    ).encode()


async def test_invalid_message_goes_to_dlq_and_is_recorded(stack: IngestionStack, app: asyncpg.Connection) -> None:
    marker = f"bad-{uuid4().hex[:8]}"
    body = json.dumps({"schema_version": "2.0", "message_id": str(uuid4()), "unit_id": marker}).encode()
    await _publish(stack.rabbitmq_url, "telemetry.reading.temperature", body)

    async def recorded() -> bool:
        count: int = await app.fetchval("SELECT count(*) FROM dlq_messages WHERE body = $1", body)
        return count == 1

    await _eventually(recorded)
    # Consumer alerthub.dlq забирает сообщение из очереди, но второй раз его не записывает: причина в x-death —
    # rejected, запись уже сделал RejectMessage (AGENTS 11.3).
    connection = await aio_pika.connect(stack.rabbitmq_url)
    async with connection:
        channel = await connection.channel()

        async def drained() -> bool:
            declared = await channel.declare_queue(DEAD_LETTER_QUEUE, passive=True)
            return declared.declaration_result.message_count == 0

        await _eventually(drained)
    assert await recorded()


async def test_door_event_updates_last_seen_in_postgres(stack: IngestionStack, app: asyncpg.Connection) -> None:
    unit_id = f"PFT-FLOW-{uuid4().hex[:8]}"
    recorded_at = datetime.now(UTC).replace(microsecond=0) - timedelta(seconds=5)
    await _publish(stack.rabbitmq_url, "telemetry.event.door", _door_message(unit_id, 7, recorded_at))

    async def flushed() -> bool:
        rows = await app.fetch("SELECT sensor, last_recorded_at FROM last_seen WHERE unit_id = $1", unit_id)
        return {row["sensor"]: row["last_recorded_at"] for row in rows} == {
            "tracker": recorded_at,
            "door1": recorded_at,
        }

    await _eventually(flushed)
    sequence = await app.fetchrow("SELECT epoch, last_seq FROM unit_sequences WHERE unit_id = $1", unit_id)
    assert (sequence["epoch"], sequence["last_seq"]) == (0, 7)
