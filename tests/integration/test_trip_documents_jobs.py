"""Проверка документов по событиям рейса и по расписанию на настоящих брокере и БД (FR-22; ТЗ 5.8; FR-5, FR-6).

trip.opened → задача documents_check → FR-5 по рейсу. Ежесуточный обход с тем же набором документов журнал
не засоряет и закрытый вручную алерт заново не открывает; новый просроченный документ — новый алерт.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import aio_pika
import asyncpg
import pytest

from alert_hub.adapters.broker.topology import TMS_EVENTS_EXCHANGE
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.application.use_cases.close_alert_manually import CloseAlertManually, ManualClose
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.domain.journal.timeline import Actor, ActorType
from helpers.database import MigratedDatabase
from helpers.documents_bridge import Document
from helpers.ingestion_stack import IngestionStack, running_ingestion
from shared.clock import to_contract_time
from tms_mock import events

TIMEOUT_SEC = 30.0


@pytest.fixture
async def stack(test_database: MigratedDatabase) -> AsyncIterator[IngestionStack]:
    """Работающий воркер приёма данных, заглушка PFT и тестовый TmsBridge документов."""
    async with running_ingestion(test_database) as running:
        yield running


async def _wait_for(check: Callable[[], Awaitable[bool]], what: str) -> None:
    deadline = time.monotonic() + TIMEOUT_SEC
    while time.monotonic() < deadline:
        if await check():
            return
        await asyncio.sleep(0.2)
    pytest.fail(f"Не дождались: {what}")


async def _publish_trip(stack: IngestionStack, event: str, tms_trip_id: str, snapshot: dict[str, object]) -> None:
    connection = await aio_pika.connect(stack.rabbitmq_url)
    async with connection:
        channel = await connection.channel(publisher_confirms=True)
        exchange = await channel.get_exchange(TMS_EVENTS_EXCHANGE)
        body = events.trip_event(event, tms_trip_id, snapshot, datetime.now(UTC))
        await exchange.publish(aio_pika.Message(json.dumps(body).encode()), event)


async def _alerts(app: asyncpg.Connection, dedup_key: str) -> list[asyncpg.Record]:
    query = "SELECT id, trip_id, status FROM alerts WHERE dedup_key = $1 ORDER BY triggered_at"
    return await app.fetch(query, dedup_key)


async def _checks_recorded(app: asyncpg.Connection, alert_id: UUID) -> int:
    count: int = await app.fetchval(
        "SELECT count(*) FROM alert_timeline WHERE alert_id = $1 AND payload ? 'documents'", alert_id
    )
    return count


async def _run_daily_check(owner: asyncpg.Connection, app: asyncpg.Connection, tms_trip_id: str) -> None:
    # Ежесуточный обход «наступил»: воркер ставит documents_check по каждому открытому рейсу и выполняет их.
    since: datetime = await app.fetchval("SELECT now()")
    await owner.execute(
        "UPDATE scheduled_jobs SET run_at = now() WHERE dedup_key = 'documents_daily_check' AND status = 'pending'"
    )

    async def done() -> bool:
        finished = await app.fetchval(
            "SELECT count(*) FROM scheduled_jobs WHERE dedup_key = $1 AND status = 'done' AND updated_at >= $2",
            f"documents_check:{tms_trip_id}:daily", since,
        )  # fmt: skip
        return bool(finished)

    await _wait_for(done, "ежесуточная проверка рейса выполнена")


async def _close_manually(test_database: MigratedDatabase, alert_id: UUID) -> None:
    engine = build_engine(test_database.app_url.replace("postgresql://", "postgresql+asyncpg://"))
    clock = SystemClock()
    close = CloseAlertManually(
        lambda: SqlIngestionUnitOfWork(engine, "test", timedelta(minutes=1)), RecordAlertEvent(clock), clock
    )
    await close.execute(ManualClose(alert_id, Actor(ActorType.USER, "operator"), "страховку продлили"))
    await engine.dispose()


async def test_trip_opened_checks_documents_and_daily_check_stays_quiet_until_they_change(
    stack: IngestionStack, test_database: MigratedDatabase, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    tms_trip_id, suffix = f"J{uuid4().hex[:8]}", uuid4().hex[:6]
    yesterday = (datetime.now(UTC) + timedelta(hours=3)).date() - timedelta(days=1)  # «вчера» по Минску
    stack.documents.set_documents(Document("trailer", f"P{suffix}", "INSURANCE", yesterday, 10))
    await _publish_trip(stack, "trip.opened", tms_trip_id, _snapshot(suffix))

    dedup_key = f"FR-5:trip:{tms_trip_id}"
    await _wait_for(lambda: _has_alerts(app, dedup_key, 1), "FR-5 после trip.opened")
    first = (await _alerts(app, dedup_key))[0]
    assert first["trip_id"] is not None  # алерт привязан к рейсу Alert Hub
    assert {"driver": "1042", "tractor": f"A{suffix}", "trailer": f"P{suffix}"} in stack.documents.requests

    await _run_daily_check(owner, app, tms_trip_id)
    assert await _checks_recorded(app, first["id"]) == 1  # тот же набор документов — журнал не растёт

    await _close_manually(test_database, first["id"])
    await _run_daily_check(owner, app, tms_trip_id)
    assert len(await _alerts(app, dedup_key)) == 1  # разобранный вручную алерт обход заново не открывает

    stack.documents.set_documents(
        Document("trailer", f"P{suffix}", "INSURANCE", yesterday, 10),
        Document("tractor", f"A{suffix}", "INSURANCE", yesterday, 10),
    )
    await _run_daily_check(owner, app, tms_trip_id)
    alerts = await _alerts(app, dedup_key)
    assert len(alerts) == 2 and alerts[1]["status"] not in ("resolved", "auto_resolved")


async def test_trip_closed_checks_documents_again(stack: IngestionStack, app: asyncpg.Connection) -> None:
    tms_trip_id, suffix = f"J{uuid4().hex[:8]}", uuid4().hex[:6]
    snapshot = events.sample_trip_snapshot(datetime.now(UTC) - timedelta(hours=8))
    snapshot["trailer"] = {"tms_trailer_id": f"P{suffix}", "plate": None}
    await _publish_trip(stack, "trip.opened", tms_trip_id, snapshot)
    await _wait_for(lambda: _audited(app, tms_trip_id, 1), "проверка без проблем при trip.opened — в AuditLog")

    in_three_days = (datetime.now(UTC) + timedelta(hours=3)).date() + timedelta(days=3)
    stack.documents.set_documents(Document("trailer", f"P{suffix}", "INSURANCE", in_three_days, 10))
    closed = {**snapshot, "status": 2, "closed_at": snapshot["planned_end"]}
    await _publish_trip(stack, "trip.closed", tms_trip_id, closed)
    await _wait_for(lambda: _has_alerts(app, f"FR-6:trip:{tms_trip_id}", 1), "FR-6 после trip.closed")


async def test_document_ending_on_the_way_is_reported(stack: IngestionStack, app: asyncpg.Connection) -> None:
    # Сегодня страховка действует, но кончится раньше планового конца рейса (D-21).
    tms_trip_id, suffix = f"J{uuid4().hex[:8]}", uuid4().hex[:6]
    today = (datetime.now(UTC) + timedelta(hours=3)).date()
    stack.documents.set_documents(Document("trailer", f"P{suffix}", "INSURANCE", today + timedelta(days=3), 0))
    planned_end = to_contract_time(datetime.now(UTC) + timedelta(days=6))
    await _publish_trip(stack, "trip.opened", tms_trip_id, {**_snapshot(suffix), "planned_end": planned_end})
    await _wait_for(lambda: _has_alerts(app, f"FR-5:trip:{tms_trip_id}", 1), "FR-5: документ кончится в пути")


def _snapshot(suffix: str) -> dict[str, object]:
    snapshot = events.sample_trip_snapshot(datetime.now(UTC) - timedelta(hours=1))
    snapshot["trailer"] = {"tms_trailer_id": f"P{suffix}", "plate": None}
    snapshot["tractor_id"] = f"A{suffix}"
    return snapshot


async def _has_alerts(app: asyncpg.Connection, dedup_key: str, count: int) -> bool:
    return len(await _alerts(app, dedup_key)) == count


async def _audited(app: asyncpg.Connection, tms_trip_id: str, count: int) -> bool:
    found = await app.fetchval(
        "SELECT count(*) FROM audit_log WHERE action = 'documents.checked' AND target_id = $1", tms_trip_id
    )
    return bool(found == count)
