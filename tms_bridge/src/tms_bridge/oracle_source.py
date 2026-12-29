"""Чтение view TMS через python-oracledb в режиме thin: клиент Oracle не нужен (ТЗ 5.10; AGENTS 1).

Каждый запрос — отдельный SELECT под пользователем только для чтения. Время ограничено call_timeout.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import oracledb

from tms_bridge.ports import AuditRecord, RowsRead, TripsRead
from tms_bridge.settings import OracleSettings
from tms_bridge.tms_rows import Row, group_trips

IN_LIST_LIMIT = 500
"""Oracle принимает не больше 1000 значений в IN."""

_TRIP = "SELECT t.*, SYS_EXTRACT_UTC(SYSTIMESTAMP) AS READ_AT FROM PERSONA.V_ALERT_TRIP t WHERE "
_OPEN = f"{_TRIP} t.WAYBILL_STATUS = 2 AND t.DATE_END IS NULL AND t.DATE_START >= SYSDATE - :max_age_days"
_NOW = "SELECT SYS_EXTRACT_UTC(SYSTIMESTAMP) AS READ_AT FROM DUAL"
_CHANGES = (
    "SELECT SOURCE, LOG_ID, TRIP_ID FROM PERSONA.V_ALERT_CHANGE WHERE TRIP_ID IS NOT NULL AND "
    "CHANGED_AT >= CAST(SYSTIMESTAMP AS TIMESTAMP) - NUMTODSINTERVAL(:window_sec, 'SECOND')"
)
_EMPLOYEES = (
    "SELECT EMPLOYEE_ID, TABN, FULL_NAME, EMAIL, PHONE, POSITION_CODE, POSITION_TITLE FROM PERSONA.V_ALERT_EMPLOYEE"
)
_ORDERS = "SELECT o.* FROM PERSONA.V_ALERT_ORDER o WHERE "
_WAITING = f"{_ORDERS} o.STARTED = 0 AND o.IS_CANCELLED = 0 AND o.ORDER_CREATED >= SYSDATE - :max_age_days"
_DOCUMENTS = (
    "SELECT SUBJECT_KIND, SUBJECT_ID, DOCUMENT_TYPE, VALID_UNTIL, WARN_DAYS FROM PERSONA.V_ALERT_DOCUMENT "
    "WHERE (SUBJECT_KIND = 'driver' AND SUBJECT_ID = :driver) OR (SUBJECT_KIND = 'tractor' AND SUBJECT_ID = :tractor) "
    "OR (SUBJECT_KIND = 'trailer' AND SUBJECT_ID = :trailer)"
)
_DOCUMENT_TYPES = "SELECT DISTINCT SUBJECT_KIND, DOCUMENT_TYPE FROM PERSONA.V_ALERT_DOCUMENT ORDER BY 1, 2"


class OracleTms:
    """Реализация TmsSource и источник документов над одним пулом соединений."""

    def __init__(self, pool: oracledb.AsyncConnectionPool, settings: OracleSettings) -> None:
        self._pool = pool
        self._settings = settings

    async def recent_changes(self, window_sec: float) -> Sequence[AuditRecord]:
        """Номера из последовательности с NOORDER, поэтому читаем окно по времени, а не «больше последнего»."""
        rows = await self._select(_CHANGES, {"window_sec": window_sec})
        return [AuditRecord(row["SOURCE"], int(row["LOG_ID"]), str(int(row["TRIP_ID"]))) for row in rows]

    async def open_trips(self, max_age_days: int) -> TripsRead:
        """Одним запросом: все рейсы снимка прочитаны на один момент времени."""
        return await self._trips(await self._select(_OPEN, {"max_age_days": max_age_days}))

    async def trips_by_ids(self, trip_ids: Iterable[str]) -> TripsRead:
        """Рейсы по номерам частями по IN_LIST_LIMIT."""
        return await self._trips(await self._select_by_ids(f"{_TRIP} t.TRIP_ID", [int(item) for item in trip_ids]))

    async def employees(self, employee_ids: Iterable[int]) -> Mapping[int, Row]:
        """Работающие сотрудники. Уволенных view не отдаёт."""
        rows = await self._select_by_ids(f"{_EMPLOYEES} WHERE EMPLOYEE_ID", list(employee_ids))
        return {int(row["EMPLOYEE_ID"]): row for row in rows}

    async def all_employees(self) -> RowsRead:
        """Время берём до чтения: правка, сделанная во время запроса, получит версию новее."""
        read_at = await self._now()
        return RowsRead(await self._select(_EMPLOYEES, {}), read_at)

    async def waiting_orders(self, max_age_days: int) -> RowsRead:
        """Заказы, которые ждут рейса."""
        read_at = await self._now()
        return RowsRead(await self._select(_WAITING, {"max_age_days": max_age_days}), read_at)

    async def orders_by_ids(self, order_ids: Iterable[str]) -> RowsRead:
        """Заказы по номерам частями по IN_LIST_LIMIT."""
        read_at = await self._now()
        return RowsRead(await self._select_by_ids(f"{_ORDERS} o.ORDER_ID", [int(item) for item in order_ids]), read_at)

    async def documents(self, subjects: Mapping[str, int | None]) -> Sequence[Row]:
        """Документы водителя, тягача и прицепа (ключи driver, tractor, trailer). None — такого участника нет."""
        return await self._select(_DOCUMENTS, dict(subjects), self._settings.documents_timeout_ms)

    async def document_types(self) -> Sequence[Row]:
        """Типы документов, которые есть в TMS: из них в консоли выбирают, что проверять (D-23)."""
        return await self._select(_DOCUMENT_TYPES, {})

    async def _trips(self, rows: Sequence[Row]) -> TripsRead:
        read_at = _utc(rows[0]["READ_AT"]) if rows else await self._now()
        utc_rows = [{**row, "READ_AT": _utc(row["READ_AT"])} for row in rows]
        return TripsRead(tuple(group_trips(utc_rows)), read_at)

    async def _now(self) -> datetime:
        return _utc((await self._select(_NOW, {}))[0]["READ_AT"])

    async def _select_by_ids(self, prefix: str, ids: list[int]) -> list[Row]:
        rows: list[Row] = []
        for start in range(0, len(ids), IN_LIST_LIMIT):
            chunk = ids[start : start + IN_LIST_LIMIT]
            names = [f"id{index}" for index in range(len(chunk))]
            placeholders = ", ".join(f":{name}" for name in names)
            rows += await self._select(f"{prefix} IN ({placeholders})", dict(zip(names, chunk, strict=True)))
        return rows

    async def _select(self, query: str, values: dict[str, Any], timeout_ms: int | None = None) -> list[Row]:
        async with self._pool.acquire() as connection:
            connection.call_timeout = timeout_ms or self._settings.timeout_ms
            with connection.cursor() as cursor:
                cursor.arraysize = 500
                await cursor.execute(query, values)
                names = [column.name for column in cursor.description or ()]
                return [dict(zip(names, row, strict=True)) for row in await cursor.fetchall()]


def _utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC)


def create_oracle_pool(settings: OracleSettings) -> oracledb.AsyncConnectionPool:
    """Пул с ограничением размера и временем ожидания: Oracle общая с TMS, лишнего не занимаем (AGENTS 9.3)."""
    return oracledb.create_pool_async(
        user=settings.user,
        password=settings.password,
        dsn=settings.dsn,
        min=0,
        max=4,
        increment=1,
        getmode=oracledb.POOL_GETMODE_TIMEDWAIT,
        wait_timeout=settings.documents_timeout_ms,
        tcp_connect_timeout=5.0,
    )
