"""Нагрузка по NFR-3 (AGENTS 4, пп. 30, 32): 5 000 трекеров × раз в 30 с × 3 = 500 сообщений в секунду.

До ответа на вопрос 10.2 ТЗ берётся допущение п. 32. Проверяется:

* все сообщения обработаны ровно один раз, ни одного в DLQ;
* задержка от recorded_at до записи в processed_messages у 99 % сообщений не больше 10 с — самый строгий бюджет 5.5
  (кнопка и сигнализация); дальше уведомление уходит через scheduled_jobs, их отставание видно в метрике п. 32;
* сверка seq 5.4 по всем 5 000 трекерам проходит под этой нагрузкой и не находит ложных расхождений.

Реплики воркера — отдельные процессы (helpers/worker_process.py), по умолчанию 4: на 4 ядрах вместе с PostgreSQL,
RabbitMQ и самим тестом это даёт p99 около 7 с. Кэш справочника parameters включён, как в production.

Тест долгий и тяжёлый, поэтому в `make check` не входит: `make load` (нужен `make test-db`).
Параметры — ALERTHUB_TEST_LOAD_UNITS, ALERTHUB_TEST_LOAD_RATE, ALERTHUB_TEST_LOAD_SEC, ALERTHUB_TEST_LOAD_REPLICAS.
"""

import asyncio
import json
import os
import sys
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import aio_pika
import asyncpg
import pytest

from alert_hub.adapters.broker.topology import PFT_TELEMETRY_EXCHANGE
from helpers.database import MigratedDatabase
from helpers.ingestion_stack import IngestionStack, running_ingestion
from pft_mock import messages
from pft_mock.registry import UNITS
from pft_mock.simulator import SimulatedUnit

pytestmark = pytest.mark.skipif(os.environ.get("ALERTHUB_TEST_LOAD") != "1", reason="нагрузка: make load")

UNIT_COUNT = int(os.environ.get("ALERTHUB_TEST_LOAD_UNITS", "5000"))
RATE_PER_SEC = int(os.environ.get("ALERTHUB_TEST_LOAD_RATE", str(UNIT_COUNT * 3 // 30)))
DURATION_SEC = int(os.environ.get("ALERTHUB_TEST_LOAD_SEC", "60"))
REPLICAS = int(os.environ.get("ALERTHUB_TEST_LOAD_REPLICAS", "4"))
LATENCY_BUDGET_SEC = 10.0
TICK_SEC = 0.1
BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
REPLICA_PYTHONPATH = os.pathsep.join(str(BACKEND_DIR / part) for part in ("src", "../mocks", "../tests"))


@pytest.fixture
async def fast_reconcile(owner: asyncpg.Connection) -> AsyncIterator[None]:
    """Сверка seq каждые 5 с, чтобы за время нагрузки она прошла несколько раз."""
    key = "reconcile_units_state_interval_sec"
    previous = await owner.fetchval("SELECT value FROM parameters WHERE key = $1", key)
    await owner.execute("UPDATE parameters SET value = '5' WHERE key = $1", key)
    await owner.execute("UPDATE scheduled_jobs SET run_at = now() WHERE kind = 'reconcile' AND status = 'pending'")
    yield
    await owner.execute("UPDATE parameters SET value = $2::jsonb WHERE key = $1", key, previous)


@pytest.fixture
async def stack(test_database: MigratedDatabase, fast_reconcile: None) -> AsyncIterator[IngestionStack]:
    """Стенд и ещё REPLICAS - 1 реплик воркера, каждая в своём процессе, как в production."""
    async with running_ingestion(test_database) as running:
        replicas = [
            await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "helpers.worker_process",
                test_database.app_url,
                running.rabbitmq_url,
                running.pft_url,
                cwd=BACKEND_DIR,
                env={**os.environ, "PYTHONPATH": REPLICA_PYTHONPATH},
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )  # fmt: skip
            for _replica in range(REPLICAS - 1)
        ]
        try:
            yield running
        finally:
            for replica in replicas:
                replica.terminate()
            await asyncio.gather(*(replica.wait() for replica in replicas))


def _units() -> list[SimulatedUnit]:
    prefix = f"PFT-LOAD-{uuid4().hex[:6]}"
    units = [
        SimulatedUnit(f"{prefix}-{index:05d}", "ТЕСТ", messages.Position(53.2, 29.2), auto_publish=False)
        for index in range(UNIT_COUNT)
    ]
    for unit in units:
        UNITS[unit.unit_id] = unit
    return units


async def _publish_load(rabbitmq_url: str, units: list[SimulatedUnit]) -> int:
    """Публикует RATE_PER_SEC сообщений в секунду DURATION_SEC секунд, трекеры по кругу; возвращает их число."""
    total = RATE_PER_SEC * DURATION_SEC
    per_tick = max(1, round(RATE_PER_SEC * TICK_SEC))
    connection = await aio_pika.connect(rabbitmq_url)
    async with connection:
        channel = await connection.channel(publisher_confirms=True)
        exchange = await channel.get_exchange(PFT_TELEMETRY_EXCHANGE)
        started = time.monotonic()
        for sent in range(0, total, per_tick):
            batch = [units[index % len(units)] for index in range(sent, min(sent + per_tick, total))]
            await asyncio.gather(*(_publish_reading(exchange, unit) for unit in batch))
            await asyncio.sleep(max(0.0, started + (sent + per_tick) / RATE_PER_SEC - time.monotonic()))
    return total


async def _publish_reading(exchange: aio_pika.abc.AbstractExchange, unit: SimulatedUnit) -> None:
    # Как PFT: сначала в свою историю (её видит сверка /units/state), потом в брокер.
    routing_key, body = unit.next_temperature(datetime.now(UTC))
    message = aio_pika.Message(json.dumps(body).encode(), delivery_mode=aio_pika.DeliveryMode.PERSISTENT)
    await exchange.publish(message, routing_key)


async def _wait_processed(app: asyncpg.Connection, started_at: datetime, total: int) -> None:
    # Считаем по processed_messages, а не по last_seq: счётчик может уйти вперёд дозапросом сверки.
    deadline = time.monotonic() + DURATION_SEC + 120
    processed = 0
    while time.monotonic() < deadline:
        processed = await app.fetchval(
            "SELECT count(*) FROM processed_messages WHERE message_time >= $1 AND source = 'pft'", started_at
        )
        if processed >= total:
            return
        await asyncio.sleep(1)
    pytest.fail(f"Обработано {processed} из {total}")


async def _latency(app: asyncpg.Connection, started_at: datetime) -> asyncpg.Record:
    return await app.fetchrow(
        "SELECT count(*) AS processed, "
        "percentile_cont(0.99) WITHIN GROUP (ORDER BY extract(epoch FROM processed_at - message_time)) AS p99, "
        "max(extract(epoch FROM processed_at - message_time)) AS worst "
        "FROM processed_messages WHERE message_time >= $1 AND source = 'pft'",
        started_at,
    )


async def _reconcile_outcome(app: asyncpg.Connection, started_at: datetime, prefix: str) -> tuple[int, int, int]:
    """Сколько сверок прошло, сколько ложных дозапросов они поставили и сколько задач упало.

    Ложные расхождения сверки — дозапросы с origin reconcile. Дозапросы из потока (origin stream) здесь возможны:
    у трекера сообщения идут раз в 10 с, и две реплики изредка берут их не по порядку; дубли отсекает
    processed_messages, поэтому отдельно проверено «ровно один раз».
    """
    reconciled = await app.fetchval(
        "SELECT count(*) FROM scheduled_jobs WHERE kind = 'reconcile' AND status = 'done' AND updated_at >= $1",
        started_at,
    )
    false_gaps = await app.fetchval(
        "SELECT count(*) FROM scheduled_jobs WHERE kind = 'gap_recovery' AND arguments->>'unit_id' LIKE $1 "
        "AND arguments->>'origin' = 'reconcile'",
        f"{prefix}%",
    )
    failed = await app.fetchval(
        "SELECT count(*) FROM scheduled_jobs WHERE status = 'failed' AND updated_at >= $1", started_at
    )
    return reconciled, false_gaps, failed


async def test_nfr3_load_keeps_latency_and_reconcile_finds_no_false_gaps(
    stack: IngestionStack, app: asyncpg.Connection
) -> None:
    units = _units()
    prefix = units[0].unit_id.rsplit("-", 1)[0]
    dlq_before = await app.fetchval("SELECT count(*) FROM dlq_messages")
    started_at = datetime.now(UTC)

    total = await _publish_load(stack.rabbitmq_url, units)
    await _wait_processed(app, started_at, total)

    stats = await _latency(app, started_at)
    print(f"NFR-3: {total} сообщений за {DURATION_SEC} с, p99 {stats['p99']:.2f} с, худшее {stats['worst']:.2f} с")  # noqa: T201
    assert stats["processed"] == total
    assert stats["p99"] <= LATENCY_BUDGET_SEC
    assert await app.fetchval("SELECT count(*) FROM dlq_messages") == dlq_before
    reconciled, false_gaps, failed = await _reconcile_outcome(app, started_at, prefix)
    assert reconciled >= 2
    assert (false_gaps, failed) == (0, 0)
