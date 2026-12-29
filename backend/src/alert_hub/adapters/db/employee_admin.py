"""PostgreSQL: сотрудники для консоли — поиск, отключённые каналы, привязки ID и коды привязки мессенджера."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.sorted_pages import ListSpec, by_number, by_text, list_queries, read_page
from alert_hub.application.ports.console_admin import EmployeeQuery, EmployeeSort, TmsPosition
from alert_hub.application.ports.pages import Page
from alert_hub.domain.identity.employee import Employee, ExternalIdentity
from alert_hub.domain.models.enums import Channel, IdentitySystem

_COLUMNS = (
    "e.id, e.tabn_hash, e.full_name, e.email, e.phone, e.supervisor_id, e.active, e.pseudonymized_at, "
    "e.muted_channels, e.created_at, COALESCE(json_agg(json_build_object('system', i.system, 'external_id', "
    "i.external_id) ORDER BY i.created_at) FILTER (WHERE i.id IS NOT NULL), '[]') AS identities"
)
_FROM = "FROM employees e LEFT JOIN external_identities i ON i.employee_id = e.id "
_SEARCH = list_queries(
    ListSpec(
        columns=_COLUMNS,
        source=_FROM + "WHERE (CAST(:pattern AS text) IS NULL OR e.full_name ILIKE :pattern OR e.email ILIKE :pattern "
        "OR e.phone ILIKE :pattern) AND (cardinality(CAST(:ids AS uuid[])) = 0 OR e.id = ANY(CAST(:ids AS uuid[])))",
        time="e.created_at",
        sorts={
            EmployeeSort.FULL_NAME: by_text("e.full_name"),
            EmployeeSort.IDENTITIES: by_number(
                "(SELECT count(*) FROM external_identities x WHERE x.employee_id = e.id)"
            ),
            EmployeeSort.MUTED_CHANNELS: by_number("cardinality(e.muted_channels)"),
        },
        row_id="e.id",
        group_by="GROUP BY e.id",
    )
)
_GET = text(f"SELECT {_COLUMNS} {_FROM}WHERE e.id = :id GROUP BY e.id")
# Название должности могли поправить в TMS: берём из самого свежего события.
_POSITIONS = text(
    "SELECT position_code AS code, count(*) AS employees, "
    "(array_agg(position_title ORDER BY tms_version DESC NULLS LAST) FILTER (WHERE position_title IS NOT NULL))[1] "
    "AS title FROM employees WHERE active AND pseudonymized_at IS NULL AND position_code IS NOT NULL "
    "GROUP BY position_code ORDER BY title NULLS LAST, position_code"
)
_MUTE = text("UPDATE employees SET muted_channels = :channels, updated_at = now() WHERE id = :id RETURNING id")
_LINK = text(
    "INSERT INTO external_identities (employee_id, system, external_id) VALUES (:id, :system, :external_id) "
    "ON CONFLICT (system, external_id) DO NOTHING"
)
_OWNER = text("SELECT employee_id FROM external_identities WHERE system = :system AND external_id = :external_id")
_UNLINK = text(
    "DELETE FROM external_identities WHERE employee_id = :id AND system = :system "
    "AND (CAST(:external_id AS text) IS NULL OR external_id = :external_id)"
)
_ADD_CODE = text(
    "INSERT INTO messenger_link_codes (code_hash, employee_id, system, expires_at) "
    "VALUES (:code_hash, :employee_id, :system, :expires_at)"
)
_CONSUME_CODE = text(
    "UPDATE messenger_link_codes SET used_at = :now WHERE code_hash = :code_hash AND system = :system "
    "AND used_at IS NULL AND expires_at > :now RETURNING employee_id"
)


class SqlEmployeeAdmin:
    """Реализация EmployeeAdmin в транзакции действия консоли."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def search(self, query: EmployeeQuery) -> Page[Employee]:
        """Сотрудники; без сортировки — от новых к старым (по дате появления в Alert Hub)."""
        pattern = None if not query.text else f"%{_escape_like(query.text)}%"
        values = {"pattern": pattern, "ids": list(query.ids)}
        rows, next_cursor = await read_page(self._connection, _SEARCH, values, query.page)
        return Page([_employee(row) for row in rows], next_cursor)

    async def get(self, employee_id: UUID) -> Employee | None:
        """Сотрудник или None."""
        row = (await self._connection.execute(_GET, {"id": employee_id})).first()
        return None if row is None else _employee(row)

    async def positions(self) -> Sequence[TmsPosition]:
        """Должности, на которых сейчас есть работающие сотрудники."""
        rows = await self._connection.execute(_POSITIONS)
        return [TmsPosition(row.code, row.title, row.employees) for row in rows]

    async def set_muted_channels(self, employee_id: UUID, channels: frozenset[Channel]) -> bool:
        """False — сотрудника нет."""
        values = {"id": employee_id, "channels": sorted(channel.value for channel in channels)}
        return (await self._connection.execute(_MUTE, values)).first() is not None

    async def link_identity(self, employee_id: UUID, system: IdentitySystem, external_id: str) -> UUID:
        """Связывает ID, если он свободен; возвращает владельца."""
        values = {"id": employee_id, "system": system.value, "external_id": external_id}
        await self._connection.execute(_LINK, values)
        owner: UUID = (await self._connection.execute(_OWNER, values)).one().employee_id
        return owner

    async def unlink_identity(self, employee_id: UUID, system: IdentitySystem, external_id: str | None) -> int:
        """Удаляет один ID сотрудника в системе или все (external_id = None)."""
        values = {"id": employee_id, "system": system.value, "external_id": external_id}
        result = await self._connection.execute(_UNLINK, values)
        return int(getattr(result, "rowcount", 0) or 0)


class SqlMessengerLinkCodes:
    """Реализация MessengerLinkCodes."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, code_hash: str, employee_id: UUID, system: IdentitySystem, expires_at: datetime) -> None:
        """Сохраняет хэш кода."""
        values = {"code_hash": code_hash, "employee_id": employee_id, "system": system.value, "expires_at": expires_at}
        await self._connection.execute(_ADD_CODE, values)

    async def consume(self, code_hash: str, system: IdentitySystem, now: datetime) -> UUID | None:
        """Гасит действующий код."""
        values = {"code_hash": code_hash, "system": system.value, "now": now}
        row = (await self._connection.execute(_CONSUME_CODE, values)).first()
        return None if row is None else UUID(str(row.employee_id))


def _escape_like(value: str) -> str:
    return value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _employee(row: Row[Any]) -> Employee:
    identities = tuple(ExternalIdentity(IdentitySystem(item["system"]), item["external_id"]) for item in row.identities)
    return Employee(
        id=row.id,
        tabn_hash=row.tabn_hash,
        full_name=row.full_name,
        email=row.email,
        phone=row.phone,
        supervisor_id=row.supervisor_id,
        active=row.active,
        identities=identities,
        pseudonymized_at=row.pseudonymized_at,
        muted_channels=frozenset(Channel(channel) for channel in row.muted_channels),
    )
