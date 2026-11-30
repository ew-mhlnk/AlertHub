"""Приёмка этапа 2 (ТЗ 9) на настоящих брокере и БД: trip.opened из TmsBridge и 20 минут температуры
вне диапазона дают ровно один алерт FR-1, который закрывается сам, с журналом и доказательствами.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import aio_pika
import asyncpg
import pytest

from alert_hub.adapters.broker.topology import PFT_TELEMETRY_EXCHANGE, TMS_EVENTS_EXCHANGE
from helpers.database import MigratedDatabase
from helpers.ingestion_stack import IngestionStack, running_ingestion
from pft_mock import messages
from tms_mock import events

TIMEOUT_SEC = 30.0
ON_THE_ROAD = messages.Position(53.2, 29.2)


@pytest.fixture
async def stack(test_database: MigratedDatabase) -> AsyncIterator[IngestionStack]:
    """Работающий воркер приёма данных и заглушка PFT."""
    async with running_ingestion(test_database) as running:
        yield running


async def _publish(channel: aio_pika.abc.AbstractChannel, exchange_name: str, routing_key: str, body: object) -> None:
    exchange = await channel.get_exchange(exchange_name)
    message = aio_pika.Message(json.dumps(body).encode(), delivery_mode=aio_pika.DeliveryMode.PERSISTENT)
    await exchange.publish(message, routing_key)


async def _wait_for_status(app: asyncpg.Connection, unit_id: str, status: str) -> list[asyncpg.Record]:
    deadline = time.monotonic() + TIMEOUT_SEC
    rows: list[asyncpg.Record] = []
    while time.monotonic() < deadline:
        rows = await app.fetch("SELECT * FROM alerts WHERE unit_id = $1", unit_id)
        if rows and all(row["status"] == status for row in rows):
            return rows
        await asyncio.sleep(0.2)
    pytest.fail(f"Алерты трекера {unit_id} не дошли до статуса {status}: {[dict(row) for row in rows]}")


async def _open_trip(channel: aio_pika.abc.AbstractChannel, trailer_id: str, start: datetime) -> str:
    tms_trip_id = str(uuid4().int)[:9]
    snapshot = events.sample_trip_snapshot(start)
    snapshot["trailer"] = {"tms_trailer_id": trailer_id, "plate": None}
    await _publish(channel, TMS_EVENTS_EXCHANGE, "trip.opened", events.trip_event("trip.opened", tms_trip_id,
                                                                                  snapshot, start))  # fmt: skip
    return tms_trip_id


async def test_twenty_minutes_out_of_range_gives_one_alert_that_closes_itself(
    stack: IngestionStack, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    unit_id, trailer_id = f"R{uuid4().hex[:8]}", str(uuid4().int)[:8]
    await owner.execute("INSERT INTO units (unit_id, tms_trailer_id) VALUES ($1, $2)", unit_id, trailer_id)
    now = datetime.now(UTC).replace(microsecond=0)
    start = now - timedelta(minutes=70)
    connection = await aio_pika.connect(stack.rabbitmq_url)
    async with connection:
        channel = await connection.channel(publisher_confirms=True)
        tms_trip_id = await _open_trip(channel, trailer_id, start - timedelta(hours=1))
        await asyncio.sleep(1)  # рейс сохранён раньше показаний — так быстрее, но и обратный порядок допустим (п. 20)
        for seq, minute in enumerate(range(0, 62, 2), start=1):
            value = 9.0 if 10 <= minute < 30 else 4.0
            base = messages.envelope(unit_id, seq, start + timedelta(minutes=minute), ON_THE_ROAD)
            body = messages.temperature(base, {1: value, 2: -18.0})
            await _publish(channel, PFT_TELEMETRY_EXCHANGE, "telemetry.reading.temperature", body)

    [alert] = await _wait_for_status(app, unit_id, "auto_resolved")
    assert alert["type_code"] == "FR-1"
    assert alert["dedup_key"] == f"FR-1:trip:{tms_trip_id}:c1"
    assert alert["triggered_at"] == start + timedelta(minutes=20)
    assert alert["resolved_at"] == start + timedelta(minutes=40)
    timeline = await app.fetch("SELECT event FROM alert_timeline WHERE alert_id = $1 ORDER BY recorded_at", alert["id"])
    assert [row["event"] for row in timeline] == ["created", "auto_resolved"]
    evidence = await app.fetch("SELECT numeric_value FROM alert_evidence WHERE alert_id = $1", alert["id"])
    assert any(float(row["numeric_value"]) == 9.0 for row in evidence)
