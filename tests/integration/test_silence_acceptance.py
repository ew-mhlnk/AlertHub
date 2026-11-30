"""Приёмка этапа 5 (ТЗ 9): остановка PFT даёт ровно один алерт «нет связи», а не по алерту на каждый трекер.

Настоящие RabbitMQ, Redis, PostgreSQL, заглушка PFT с частым heartbeat и тот же воркер, что в Docker Compose.
Пороги и интервалы сокращены правкой справочников, без изменения кода (FR-11). Трекеры, ни разу не присылавшие
данных, тоже контролируются: после возврата связи по ним открывается FR-8 (ТЗ 9, этап 5), а при
длинном молчании подключается следующая ступень лестницы порогов (ТЗ 10.1).
"""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack
from datetime import datetime

import asyncpg
import pytest

from alert_hub.adapters.broker.declare_topology import declare_topology
from helpers.database import MigratedDatabase
from helpers.documents_bridge import DocumentsBridge, running_documents_bridge
from helpers.escalation_db import employee
from helpers.ingestion_stack import build_test_worker, clear_redis, recreate_vhost, running_pft_mock

HEARTBEAT_INTERVAL_SEC = 0.3
WAIT_TIMEOUT_SEC = 30.0
SILENT_UNITS = 20
FAST_PARAMETERS = {"pft_heartbeat_timeout_sec": "2", "liveness_check_interval_sec": "1", "liveness_grace_sec": "0"}


@pytest.fixture
async def fast_liveness(owner: asyncpg.Connection) -> AsyncIterator[None]:
    """Короткие таймауты и пороги вместо минут и часов — правкой справочников (FR-11)."""
    previous = dict(await owner.fetch("SELECT key, value FROM parameters WHERE key = ANY($1)", list(FAST_PARAMETERS)))
    thresholds = await owner.fetch("SELECT id, silence_sec FROM liveness_thresholds")
    for key, value in FAST_PARAMETERS.items():
        await owner.execute("UPDATE parameters SET value = $2::jsonb WHERE key = $1", key, value)
    # Пока PFT на связи, FR-8 не нужен: порог трекера поднимем, а опустим уже после обрыва связи.
    await owner.execute("UPDATE liveness_thresholds SET silence_sec = 86400 WHERE level = 0")
    # Паузу п. 25 от воркеров прошлых тестов (по 10 минут) снимаем: уже назначенную паузу код не укорачивает.
    await owner.execute("UPDATE pft_link SET silence_grace_until = NULL WHERE source = 'pft'")
    # Проверку, поставленную прошлыми тестами по интервалу 60 с, переносим на «сейчас» (AGENTS 4, п. 22).
    await owner.execute("UPDATE scheduled_jobs SET run_at = now() WHERE kind = 'liveness_check' AND status = 'pending'")
    yield
    for key, value in previous.items():
        await owner.execute("UPDATE parameters SET value = $2::jsonb WHERE key = $1", key, value)
    for row in thresholds:
        await owner.execute(
            "UPDATE liveness_thresholds SET silence_sec = $2 WHERE id = $1", row["id"], row["silence_sec"]
        )


async def _wait_for(check: Callable[[], Awaitable[bool]], description: str) -> None:
    deadline = time.monotonic() + WAIT_TIMEOUT_SEC
    while time.monotonic() < deadline:
        if await check():
            return
        await asyncio.sleep(0.2)
    pytest.fail(f"За {WAIT_TIMEOUT_SEC} с не дождались: {description}")


async def _count(app: asyncpg.Connection, type_code: str, since: datetime, unit_prefix: str = "") -> int:
    count: int = await app.fetchval(
        "SELECT count(*) FROM alerts WHERE type_code = $1 AND triggered_at >= $2 AND coalesce(unit_id, '') LIKE $3",
        type_code,
        since,
        unit_prefix + "%",
    )
    return count


async def _heartbeat_since(app: asyncpg.Connection, since: datetime) -> bool:
    last: datetime | None = await app.fetchval("SELECT last_heartbeat_at FROM pft_link WHERE source = 'pft'")
    return last is not None and last >= since


async def _link_alert_closed(app: asyncpg.Connection, since: datetime) -> bool:
    status = await app.fetchval("SELECT status FROM alerts WHERE type_code = 'FR-7' AND triggered_at >= $1", since)
    return status == "auto_resolved"


async def _lose_link_and_check_suppression(app: asyncpg.Connection, owner: asyncpg.Connection, since: datetime) -> None:
    await _wait_for(lambda: _count_is(app, "FR-7", since, 1), "алерт FR-7 после остановки PFT")
    # Связи нет. Добавляем трекеры, которые ни разу не присылали данных, и опускаем порог до 1 с:
    # без FR-15 каждая проверка открыла бы FR-8 по всем трекерам сразу.
    await owner.execute(
        "INSERT INTO units (unit_id, monitoring_since) SELECT 'SILENT-' || n, now() - interval '1 hour' "
        "FROM generate_series(1, $1) AS n",
        SILENT_UNITS,
    )
    await owner.execute("UPDATE liveness_thresholds SET silence_sec = 1 WHERE level = 0")
    await asyncio.sleep(4)  # несколько проверок раз в секунду
    assert await _count(app, "FR-7", since) == 1
    assert await _count(app, "FR-8", since) == 0
    assert await _count(app, "FR-9", since) == 0


async def _count_is(app: asyncpg.Connection, type_code: str, since: datetime, expected: int) -> bool:
    return await _count(app, type_code, since) == expected


async def _silent_units_alerted(app: asyncpg.Connection, since: datetime) -> bool:
    return await _count(app, "FR-8", since, "SILENT-") == SILENT_UNITS


async def _silent_units_raised(app: asyncpg.Connection, since: datetime) -> bool:
    # Ступень 1 вне рейса — техслужба (ТЗ 10.1): новый получатель с назначением на уровне 1.
    count: int = await app.fetchval(
        "SELECT count(*) FROM alerts JOIN alert_assignments AS assignments ON assignments.alert_id = alerts.id "
        "JOIN liveness_levels AS levels ON levels.alert_id = alerts.id WHERE alerts.type_code = 'FR-8' "
        "AND alerts.unit_id LIKE 'SILENT-%' AND alerts.triggered_at >= $1 AND assignments.level = 1 "
        "AND assignments.role = 'tech' AND levels.level = 1",
        since,
    )
    return count == SILENT_UNITS


async def _raise_to_next_step(app: asyncpg.Connection, owner: asyncpg.Connection, since: datetime) -> None:
    technician = await employee(owner, f"tech-{since.timestamp()}@example.test")
    await owner.execute("INSERT INTO role_assignments (role, employee_id) VALUES ('tech', $1)", technician)
    await owner.execute(
        "UPDATE liveness_thresholds SET silence_sec = 2 "
        "WHERE subject = 'tracker' AND context = 'off_trip' AND level = 1"
    )
    await _wait_for(lambda: _silent_units_raised(app, since), "техслужба подключена на ступени 1")


async def test_pft_outage_gives_one_link_alert_and_control_resumes_after_it(
    test_database: MigratedDatabase, fast_liveness: None, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    since: datetime = await app.fetchval("SELECT now()")
    rabbitmq_url = await recreate_vhost()
    await clear_redis()
    await declare_topology(rabbitmq_url)
    stop = asyncio.Event()
    async with running_documents_bridge(DocumentsBridge()) as documents_url, AsyncExitStack() as pft:
        pft_url = await pft.enter_async_context(running_pft_mock(rabbitmq_url, HEARTBEAT_INTERVAL_SEC))
        worker = asyncio.create_task(build_test_worker(test_database, rabbitmq_url, pft_url, documents_url).run(stop))
        try:
            await _wait_for(lambda: _heartbeat_since(app, since), "heartbeat PFT дошёл до Alert Hub")
            await pft.aclose()  # PFT остановлена: heartbeat больше не приходит
            await _lose_link_and_check_suppression(app, owner, since)
            async with running_pft_mock(rabbitmq_url, HEARTBEAT_INTERVAL_SEC):
                await _wait_for(lambda: _link_alert_closed(app, since), "FR-7 закрылся сам после возврата heartbeat")
                await _wait_for(lambda: _silent_units_alerted(app, since), "FR-8 по трекерам без данных")
                await _raise_to_next_step(app, owner, since)
            assert await _count(app, "FR-7", since) == 1
        finally:
            stop.set()
            await asyncio.wait_for(worker, timeout=30)
