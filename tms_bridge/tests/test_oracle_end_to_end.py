"""Настоящие Oracle, PostgreSQL и RabbitMQ: правка в TMS доходит до очереди Alert Hub (приёмка ТЗ на TmsBridge).

Запускается, когда задан TMS_BRIDGE_TEST_ORACLE_DSN (make check-tms-bridge). Таблицы PERSONA — учебные,
а view и права ставятся теми же скриптами sql/, что и на рабочую базу.
"""

import asyncio
import contextlib
import json
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import aio_pika
import asyncpg
import oracledb
import pytest

from contracts import problems
from tms_bridge.oracle_source import OracleTms, create_oracle_pool
from tms_bridge.settings import OracleSettings, Settings, SyncSettings
from tms_bridge.status import BridgeStatus, Role
from tms_bridge.worker import BridgeWorker

DSN = os.environ.get("TMS_BRIDGE_TEST_ORACLE_DSN", "")
SYSTEM_PASSWORD = os.environ.get("TMS_BRIDGE_TEST_ORACLE_PASSWORD", "")
POSTGRES_URL = os.environ.get("TMS_BRIDGE_TEST_DATABASE_URL", "")
RABBIT_URL = os.environ.get("TMS_BRIDGE_TEST_RABBITMQ_URL", "")
LOCAL_PASSWORD = "local_test_only_1"  # учебная база в контейнере
ROOT = Path(__file__).resolve().parents[1]
MINSK = ZoneInfo("Europe/Minsk")
pytestmark = pytest.mark.skipif(not DSN, reason="нет учебной Oracle")


def _statements(text: str) -> list[str]:
    without_comments = re.sub(r"--[^\n]*", "", text)
    separator = r"\n/\s*(?:\n|$)" if "TRIGGER" in without_comments else r";\s*(?:\n|$)"
    return [part.strip() for part in re.split(separator, without_comments) if part.strip()]


async def _execute(connection: oracledb.AsyncConnection, text: str) -> None:
    for statement in _statements(text):
        await connection.execute(statement)
    await connection.commit()


async def _drop_user(connection: oracledb.AsyncConnection, name: str) -> None:
    with contextlib.suppress(oracledb.DatabaseError):  # пользователя ещё нет
        await connection.execute(f"DROP USER {name} CASCADE")


@pytest.fixture
async def tms() -> AsyncIterator[oracledb.AsyncConnection]:
    """Учебная PERSONA с view и ALERTHUB_RO. Соединение — под PERSONA, как правит данные TMS."""
    async with oracledb.connect_async(user="SYSTEM", password=SYSTEM_PASSWORD, dsn=DSN) as admin:
        await _drop_user(admin, "ALERTHUB_RO")
        await _drop_user(admin, "PERSONA")
        await admin.execute(f"CREATE USER PERSONA IDENTIFIED BY {LOCAL_PASSWORD} QUOTA UNLIMITED ON USERS")
        await admin.execute(
            "GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, CREATE TRIGGER, CREATE SEQUENCE TO PERSONA"
        )
        async with oracledb.connect_async(user="PERSONA", password=LOCAL_PASSWORD, dsn=DSN) as persona:
            for name in ("persona_schema.sql", "persona_audit_triggers.sql"):
                await _execute(persona, (ROOT / "tests/oracle" / name).read_text(encoding="utf-8"))
            await _execute(persona, (ROOT / "sql/01_views.sql").read_text(encoding="utf-8"))
            user_script = (
                (ROOT / "sql/02_user.sql").read_text(encoding="utf-8").replace("${ro_password}", LOCAL_PASSWORD)
            )
            only_sql = "\n".join(line for line in user_script.splitlines() if line.startswith(("CREATE", "GRANT")))
            await _execute(admin, only_sql)
            await _execute(persona, (ROOT / "tests/oracle/seed.sql").read_text(encoding="utf-8"))
            yield persona


@dataclass
class Stand:
    """Работающий мост и очередь, из которой читал бы Alert Hub."""

    tms: oracledb.AsyncConnection
    queue: aio_pika.abc.AbstractQueue
    records: aio_pika.abc.AbstractQueue
    """Сотрудники и заказы вне рейсов — отдельно, чтобы порядок событий рейса не зависел от них."""
    status: BridgeStatus

    async def change(self, statement: str) -> None:
        """Правка в TMS с коммитом."""
        await self.tms.execute(statement)
        await self.tms.commit()

    async def next_event(self) -> dict[str, Any]:
        """Следующее событие рейса."""
        return await self._next(self.queue)

    async def next_record(self) -> dict[str, Any]:
        """Следующее событие сотрудника или заказа вне рейса."""
        return await self._next(self.records)

    async def _next(self, queue: aio_pika.abc.AbstractQueue) -> dict[str, Any]:
        """Событие, проверенное по контракту."""
        async with asyncio.timeout(20):
            while (message := await queue.get(fail=False)) is None:  # noqa: ASYNC110 — очередь опрашивается
                await asyncio.sleep(0.1)
        await message.ack()
        body: dict[str, Any] = json.loads(message.body)
        assert problems("tms-events.schema.json", body) == []
        return body


def _settings() -> Settings:
    return Settings(
        oracle=OracleSettings(DSN, "ALERTHUB_RO", LOCAL_PASSWORD),
        rabbitmq_url=RABBIT_URL,
        state_database_url=POSTGRES_URL,
        tms_zone=MINSK,
        sync=SyncSettings(poll_sec=0.2, quiet_sec=0.6, max_wait_sec=3, full_sync_sec=1.5, employee_sync_sec=1.5),
    )


async def _reset_state() -> None:
    connection = await asyncpg.connect(POSTGRES_URL)
    try:
        await connection.execute("CREATE SCHEMA IF NOT EXISTS tms_bridge")
        for table in ("published_trips", "published_orders", "published_employees"):
            await connection.execute(f"DROP TABLE IF EXISTS tms_bridge.{table}")
    finally:
        await connection.close()


@contextlib.asynccontextmanager
async def _running_bridge() -> AsyncIterator[BridgeStatus]:
    settings, status = _settings(), BridgeStatus(1.5)
    pool = create_oracle_pool(settings.oracle)
    task = asyncio.create_task(BridgeWorker(settings, OracleTms(pool, settings.oracle), status).run())
    try:
        yield status
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await pool.close(force=True)


@pytest.fixture
async def stand(tms: oracledb.AsyncConnection) -> AsyncIterator[Stand]:
    """Мост с пустой памятью и своя временная очередь на tms.events."""
    await _reset_state()
    async with await aio_pika.connect_robust(RABBIT_URL) as broker:
        channel = await broker.channel()
        exchange = await channel.declare_exchange("tms.events", aio_pika.ExchangeType.TOPIC, durable=True)
        queue = await channel.declare_queue(exclusive=True)
        await queue.bind(exchange, "trip.*")
        await queue.bind(exchange, "order.cancelled")
        records = await channel.declare_queue(exclusive=True)
        await records.bind(exchange, "order.updated")
        await records.bind(exchange, "employee.*")
        async with _running_bridge() as status:
            yield Stand(tms, queue, records, status)


async def test_trip_life_from_waybill_to_deletion(stand: Stand) -> None:
    opened = await stand.next_event()
    assert (opened["event"], opened["tms_trip_id"]) == ("trip.opened", "100")  # забытый рейс 99 не отправлен
    snapshot = opened["snapshot"]
    assert snapshot["trailer"] == {"tms_trailer_id": "4", "plate": "A1234B-7"}
    assert [(item["role"], item["tabn"]) for item in snapshot["employees"]] == [("driver", "1010"), ("manager", "1020")]
    [leg] = snapshot["legs"]
    assert leg["loading_point"]["radius_m"] == 300 and leg["unloading_point"]["lat"] is None

    await stand.change("UPDATE TIREIS SET MAXTEMP = 8 WHERE KIREIS = 900")
    updated = await stand.next_event()
    assert updated["snapshot"]["legs"][0]["compartments"][0]["temp_max"] == 8
    assert updated["snapshot_version"] > opened["snapshot_version"]

    # Точки, статусы водителя и заказы аудита не имеют: их находит полная сверка (D-12).
    await stand.change("UPDATE TPOINTS SET LAT = 52.4345, LON = 30.9754, RADIUS = 300 WHERE KP = 2")
    assert (await stand.next_event())["snapshot"]["legs"][0]["unloading_point"]["radius_m"] == 300
    await stand.change("INSERT INTO TZACAZ_STATUS VALUES (1, 500, SYSDATE, 'DEPARTED', 'UNLOADING', NULL)")
    assert (await stand.next_event())["snapshot"]["legs"][0]["unloaded_at"] is not None
    await stand.change("UPDATE TZACAZ SET IS_CANCELLED = 1, CANCELLED_AT = SYSDATE WHERE KZAC = 500")
    assert [(await stand.next_event())["event"] for _ in range(2)] == ["order.cancelled", "trip.updated"]

    await stand.change("UPDATE TGREIS SET DATE_K = SYSDATE WHERE KREIS = 100")
    assert (await stand.next_event())["event"] == "trip.closed"
    await stand.change("UPDATE TGREIS SET DATE_K = NULL WHERE KREIS = 100")
    assert (await stand.next_event())["event"] == "trip.opened"
    await stand.change("DELETE FROM TGREIS WHERE KREIS = 100")
    assert (await stand.next_event())["event"] == "trip.cancelled"


async def test_employees_and_waiting_order(stand: Stand) -> None:
    first = [await stand.next_record() for _ in range(3)]
    staff = {body["tms_employee_id"]: body["snapshot"] for body in first if body["event"] == "employee.updated"}
    assert staff["20"]["position_title"] == "главный бухгалтер"
    assert staff["20"]["position_code"] == "7" and "30" not in staff  # уволенного Alert Hub не узнаёт
    [order] = [body for body in first if body["event"] == "order.updated"]
    assert (order["tms_order_id"], order["snapshot"]["manager"]["tms_employee_id"]) == ("501", "20")
    assert order["snapshot"]["order"]["unloading_point"] is None  # точку менеджер ещё не выбрал

    await stand.change("UPDATE TZACAZ SET KPRAZ = 1 WHERE KZAC = 501")
    assert (await stand.next_record())["snapshot"]["order"]["unloading_point"]["tms_point_id"] == "1"
    await stand.change("UPDATE TZACAZ SET IS_CANCELLED = 1 WHERE KZAC = 501")
    assert (await stand.next_record())["snapshot"] == {"state": "gone"}
    await stand.change("UPDATE TSOTR SET PRDEL = SYSDATE - 1 WHERE ID = 20")
    dismissed = await stand.next_record()
    assert (dismissed["tms_employee_id"], dismissed["snapshot"]) == ("20", {"active": False})


async def test_changes_during_downtime_are_not_lost(stand: Stand) -> None:
    await stand.next_event()
    async with _running_bridge() as standby:  # вторая копия ждёт, пока жива первая
        while standby.role is not Role.STANDBY:  # noqa: ASYNC110 — роль меняет другая задача
            await asyncio.sleep(0.05)
    connection = await asyncpg.connect(POSTGRES_URL)
    try:
        # Обрываем соединение ведущей копии: блокировка потеряна, цикл начинается заново с полной сверки.
        await stand.change("UPDATE TPUTLIST SET KPRIC = NULL WHERE KPUTLIST = 7")
        await connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_locks WHERE locktype = 'advisory' AND objid = 5100712"
        )
    finally:
        await connection.close()
    assert (await stand.next_event())["snapshot"]["trailer"] is None


async def test_reader_sees_only_views_and_documents_are_fast(tms: oracledb.AsyncConnection) -> None:
    settings = _settings().oracle
    pool = create_oracle_pool(settings)
    try:
        rows = await OracleTms(pool, settings).documents({"driver": 10, "tractor": None, "trailer": 4})
        assert sorted((row["SUBJECT_KIND"], row["DOCUMENT_TYPE"]) for row in rows) == [
            ("driver", "MED"),
            ("trailer", "Страховка"),
        ]
        types = await OracleTms(pool, settings).document_types()
        assert ("trailer", "Страховка") in [(row["SUBJECT_KIND"], row["DOCUMENT_TYPE"]) for row in types]
        async with pool.acquire() as connection:
            for forbidden in ("SELECT * FROM PERSONA.TSOTR", "DELETE FROM PERSONA.V_ALERT_TRIP"):
                with pytest.raises(oracledb.DatabaseError):
                    await connection.execute(forbidden)
    finally:
        await pool.close(force=True)
