"""Память TmsBridge в PostgreSQL и выбор ведущей копии (NFR-4; D-12).

Все записи идут через то же соединение, которое держит блокировку. Оборвалось соединение — копия сразу
теряет и право публиковать, и возможность писать состояние, поэтому двух ведущих не бывает.
"""

from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass

import asyncpg

from tms_bridge.events import PublishedTrip
from tms_bridge.records import EMPLOYEES, ORDERS, PublishedRecord, RecordKind
from tms_bridge.tms_rows import TripState

LEADER_LOCK = 5_100_712
"""Номер advisory-блокировки ведущей копии. Произвольный, но один для всех копий."""

_CREATE = """
CREATE TABLE IF NOT EXISTS tms_bridge.published_trips (
    trip_id text PRIMARY KEY,
    state text NOT NULL CHECK (state IN ('open', 'closed', 'cancelled')),
    content_hash text NOT NULL,
    cancelled_orders text[] NOT NULL,
    version timestamptz NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""
_CREATE_RECORDS = """
CREATE TABLE IF NOT EXISTS tms_bridge.{table} (
    record_id text PRIMARY KEY,
    tracked boolean NOT NULL,
    content_hash text NOT NULL,
    version timestamptz NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""
_GET = (
    "SELECT trip_id, state, content_hash, cancelled_orders, version FROM tms_bridge.published_trips "
    "WHERE trip_id = ANY($1::text[])"
)
_OPEN_IDS = "SELECT trip_id FROM tms_bridge.published_trips WHERE state = 'open'"
_SAVE = (
    "INSERT INTO tms_bridge.published_trips (trip_id, state, content_hash, cancelled_orders, version) "
    "VALUES ($1, $2, $3, $4, $5) ON CONFLICT (trip_id) DO UPDATE SET state = EXCLUDED.state, "
    "content_hash = EXCLUDED.content_hash, cancelled_orders = EXCLUDED.cancelled_orders, "
    "version = EXCLUDED.version, updated_at = now()"
)


class SqlPublishedTrips:
    """Реализация PublishedTrips поверх соединения ведущей копии."""

    def __init__(self, connection: asyncpg.Connection) -> None:
        self._connection = connection

    async def get(self, trip_ids: Iterable[str]) -> Mapping[str, PublishedTrip]:
        """Отправленное по рейсам одним запросом."""
        rows = await self._connection.fetch(_GET, list(trip_ids))
        return {
            row["trip_id"]: PublishedTrip(
                trip_id=row["trip_id"],
                state=TripState(row["state"]),
                content_hash=row["content_hash"],
                cancelled_orders=frozenset(row["cancelled_orders"]),
                version=row["version"],
            )
            for row in rows
        }

    async def open_trip_ids(self) -> frozenset[str]:
        """Рейсы, открытые по последней отправке."""
        return frozenset(row["trip_id"] for row in await self._connection.fetch(_OPEN_IDS))

    async def save(self, trip: PublishedTrip) -> None:
        """Вставка или замена строки рейса."""
        await self._connection.execute(
            _SAVE, trip.trip_id, trip.state.value, trip.content_hash, sorted(trip.cancelled_orders), trip.version
        )


class SqlPublishedRecords:
    """Реализация PublishedRecords. Имя таблицы — только из RecordKind, снаружи оно не приходит."""

    def __init__(self, connection: asyncpg.Connection, kind: RecordKind) -> None:
        self._connection = connection
        self._table = f"tms_bridge.{kind.table}"

    async def get(self, record_ids: Iterable[str]) -> Mapping[str, PublishedRecord]:
        """Отправленное по номерам одним запросом."""
        query = f"SELECT record_id, tracked, content_hash, version FROM {self._table} WHERE record_id = ANY($1::text[])"
        rows = await self._connection.fetch(query, list(record_ids))
        return {row["record_id"]: PublishedRecord(**dict(row)) for row in rows}

    async def tracked_ids(self) -> frozenset[str]:
        """Записи, за которыми ещё следим."""
        rows = await self._connection.fetch(f"SELECT record_id FROM {self._table} WHERE tracked")
        return frozenset(row["record_id"] for row in rows)

    async def save(self, record: PublishedRecord) -> None:
        """Вставка или замена строки."""
        await self._connection.execute(
            f"INSERT INTO {self._table} (record_id, tracked, content_hash, version) VALUES ($1, $2, $3, $4) "
            "ON CONFLICT (record_id) DO UPDATE SET tracked = EXCLUDED.tracked, content_hash = EXCLUDED.content_hash, "
            "version = EXCLUDED.version, updated_at = now()",
            record.record_id, record.tracked, record.content_hash, record.version,
        )  # fmt: skip


@dataclass(frozen=True, slots=True)
class BridgeMemory:
    """Память ведущей копии: рейсы, заказы вне рейсов и сотрудники."""

    trips: SqlPublishedTrips
    orders: SqlPublishedRecords
    employees: SqlPublishedRecords


@asynccontextmanager
async def leadership(database_url: str) -> AsyncIterator[BridgeMemory | None]:
    """Память, если эта копия стала ведущей, или None, если ведущая уже есть. Блокировка живёт до выхода."""
    connection = await asyncpg.connect(database_url, timeout=10, command_timeout=30)
    try:
        if not await connection.fetchval("SELECT pg_try_advisory_lock($1)", LEADER_LOCK):
            yield None
            return
        await connection.execute(_CREATE)
        for kind in (ORDERS, EMPLOYEES):
            await connection.execute(_CREATE_RECORDS.format(table=kind.table))
        yield BridgeMemory(
            SqlPublishedTrips(connection),
            SqlPublishedRecords(connection, ORDERS),
            SqlPublishedRecords(connection, EMPLOYEES),
        )
    finally:
        await connection.close(timeout=5)
