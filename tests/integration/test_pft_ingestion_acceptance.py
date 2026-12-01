"""Приёмка этапа 1 (ТЗ 9): 1000 сообщений, 20 пропущено, 10 продублировано — все 1000 обработаны ровно один раз.

Пропуски внутри потока находит SequenceTracker по seq, пропущенный «хвост» (последнее сообщение) — Reconciler
по GET /units/state; оба вида забираются GapRecovery через REST (5.3, 5.4). Дубли отсекаются по message_id (NFR-2).
"""

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import asyncpg
import httpx
import pytest

from helpers.database import MigratedDatabase
from helpers.ingestion_stack import IngestionStack, running_ingestion

ACCEPTANCE_TIMEOUT_SEC = 60.0


@pytest.fixture
async def fast_reconcile(owner: asyncpg.Connection) -> AsyncIterator[None]:
    """Сверка seq раз в секунду вместо 5 минут — правкой справочника, без изменения кода (FR-11)."""
    # Окно «сообщение ещё в очереди» — 0: «хвост» сценария записан у PFT только что (0024).
    keys = ("reconcile_units_state_interval_sec", "reconcile_in_flight_grace_sec")
    previous = await owner.fetch("SELECT key, value FROM parameters WHERE key = ANY($1::text[])", list(keys))
    await owner.execute("UPDATE parameters SET value = '1' WHERE key = $1", keys[0])
    await owner.execute("UPDATE parameters SET value = '0' WHERE key = $1", keys[1])
    # Следующий запуск, поставленный предыдущими тестами по старому интервалу, переносим на «сейчас»:
    # новый интервал действует только для новых задач (AGENTS 4, п. 22).
    await owner.execute("UPDATE scheduled_jobs SET run_at = now() WHERE kind = 'reconcile' AND status = 'pending'")
    yield
    for row in previous:
        await owner.execute("UPDATE parameters SET value = $2::jsonb WHERE key = $1", row["key"], row["value"])


@pytest.fixture
async def stack(test_database: MigratedDatabase, fast_reconcile: None) -> AsyncIterator[IngestionStack]:
    """Работающий воркер приёма данных и заглушка PFT."""
    async with running_ingestion(test_database) as running:
        yield running


async def _start_scenario(pft_url: str) -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=pft_url, timeout=30) as client:
        response = await client.post("/scenarios/acceptance", json={"count": 1000, "skip": 20, "duplicate": 10})
        response.raise_for_status()
        plan: dict[str, Any] = response.json()
        return plan


async def _processed_count(connection: asyncpg.Connection, message_ids: list[UUID]) -> int:
    count: int = await connection.fetchval(
        "SELECT count(*) FROM processed_messages WHERE message_id = ANY($1::uuid[])", message_ids
    )
    return count


async def _wait_until_done(connection: asyncpg.Connection, unit_id: str, message_ids: list[UUID]) -> None:
    deadline = time.monotonic() + ACCEPTANCE_TIMEOUT_SEC
    while time.monotonic() < deadline:
        processed = await _processed_count(connection, message_ids)
        open_gaps = await connection.fetchval(
            "SELECT count(*) FROM scheduled_jobs WHERE kind = 'gap_recovery' AND status IN ('pending', 'running') "
            "AND arguments->>'unit_id' = $1",
            unit_id,
        )
        if processed == len(message_ids) and open_gaps == 0:
            return
        await asyncio.sleep(0.2)
    pytest.fail(f"За {ACCEPTANCE_TIMEOUT_SEC} с обработано {processed} из {len(message_ids)}, дозапросов {open_gaps}")


async def _recovered_through_rest(pft_url: str, unit_id: str) -> set[int]:
    async with httpx.AsyncClient(base_url=pft_url, timeout=10) as client:
        response = await client.get("/scenarios/telemetry-requests", params={"unit_id": unit_id})
        response.raise_for_status()
        return {seq for request in response.json()["items"] for seq in request["returned_seqs"]}


async def test_1000_messages_with_20_gaps_and_10_duplicates_are_processed_exactly_once(
    stack: IngestionStack, app: asyncpg.Connection
) -> None:
    plan = await _start_scenario(stack.pft_url)
    unit_id = plan["unit_id"]
    message_ids = [UUID(message_id) for message_id in plan["message_ids"]]
    assert len(message_ids) == 1000
    assert plan["published"] == 1000 - 20 + 10
    assert 1000 in plan["skipped_seqs"]

    await _wait_until_done(app, unit_id, message_ids)

    # Ровно один раз: строк в processed_messages столько же, сколько разных сообщений (дубли не записаны).
    assert await _processed_count(app, message_ids) == 1000
    # Пропуски забраны именно REST-дозапросом, включая «хвост», который виден только сверке 5.4.
    assert set(plan["skipped_seqs"]) <= await _recovered_through_rest(stack.pft_url, unit_id)
    sequence = await app.fetchrow("SELECT epoch, last_seq FROM unit_sequences WHERE unit_id = $1", unit_id)
    assert (sequence["epoch"], sequence["last_seq"]) == (0, 1000)
    failed_jobs = await app.fetchval("SELECT count(*) FROM scheduled_jobs WHERE status = 'failed'")
    assert failed_jobs == 0
    assert await app.fetchval("SELECT count(*) FROM dlq_messages WHERE source = 'pft'") == 0
