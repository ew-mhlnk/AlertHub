"""Стенд тестов отказов: воркер приёма данных на настоящих брокере, БД и Redis, сверка seq раз в секунду."""

from collections.abc import AsyncIterator

import asyncpg
import pytest

from helpers.database import MigratedDatabase
from helpers.ingestion_stack import IngestionStack, running_ingestion


@pytest.fixture
async def fast_reconcile(owner: asyncpg.Connection) -> AsyncIterator[None]:
    """Сверка seq раз в секунду: «хвост» сценария приёмки находится только ею (5.4)."""
    # Окно «сообщение ещё в очереди» — 0: «хвост» сценария записан у PFT только что (0024).
    keys = ("reconcile_units_state_interval_sec", "reconcile_in_flight_grace_sec")
    previous = await owner.fetch("SELECT key, value FROM parameters WHERE key = ANY($1::text[])", list(keys))
    await owner.execute("UPDATE parameters SET value = '1' WHERE key = $1", keys[0])
    await owner.execute("UPDATE parameters SET value = '0' WHERE key = $1", keys[1])
    await owner.execute("UPDATE scheduled_jobs SET run_at = now() WHERE kind = 'reconcile' AND status = 'pending'")
    yield
    for row in previous:
        await owner.execute("UPDATE parameters SET value = $2::jsonb WHERE key = $1", row["key"], row["value"])


@pytest.fixture
async def stack(test_database: MigratedDatabase, fast_reconcile: None) -> AsyncIterator[IngestionStack]:
    """Работающий воркер приёма данных и заглушка PFT."""
    async with running_ingestion(test_database) as running:
        yield running
