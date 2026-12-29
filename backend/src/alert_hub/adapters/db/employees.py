"""PostgreSQL: карточки сотрудников, их внешние ID и ответственные по рейсу (ТЗ 5.9, 6.1; AGENTS 4, п. 23).

Персональные данные живут только в employees и external_identities; журналы ссылаются на employee_id.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.employees import EmployeeCard, Employment, Responsible
from alert_hub.domain.identity.employee import Employee, ExternalIdentity
from alert_hub.domain.models.enums import Channel, IdentitySystem

_COLUMNS = (
    "e.id, e.tabn_hash, e.full_name, e.email, e.phone, e.supervisor_id, e.active, e.pseudonymized_at, "
    "e.muted_channels, e.tms_version"
)
_GET = text(f"SELECT {_COLUMNS} FROM employees e WHERE e.id = :id")
_FIND_BY_EXTERNAL = text(
    f"SELECT {_COLUMNS} FROM employees e JOIN external_identities i ON i.employee_id = e.id "
    "WHERE i.system = :system AND i.external_id = :external_id"
)
_IDENTITIES = text("SELECT system, external_id FROM external_identities WHERE employee_id = :id ORDER BY created_at")
_LOCK_TABN = text("SELECT pg_advisory_xact_lock(hashtextextended(:tabn_hash, 0))")
_FIND_BY_TABN = text(f"SELECT {_COLUMNS} FROM employees e WHERE e.tabn_hash = :tabn_hash")
# Псевдонимизированная карточка не оживает: её ФИО и контакты не восстанавливаются (AGENTS 4, п. 23).
_UPSERT = text(
    "INSERT INTO employees (tabn_hash, tabn, full_name, email, phone) VALUES (:tabn_hash, :tabn, :full_name, "
    ":email, :phone) ON CONFLICT (tabn_hash) DO UPDATE SET full_name = EXCLUDED.full_name, email = EXCLUDED.email, "
    "phone = EXCLUDED.phone, updated_at = now() WHERE employees.pseudonymized_at IS NULL RETURNING id"
)
_ID_BY_TABN = text("SELECT id FROM employees WHERE tabn_hash = :tabn_hash")
_SAVE_EMPLOYMENT = text(
    "UPDATE employees SET position_code = :position_code, position_title = :position_title, active = :active, "
    "tms_version = :version, updated_at = now() WHERE id = :id"
)
_EXTERNAL_IDS = text(
    "SELECT external_id FROM external_identities WHERE employee_id = :id AND system = :system ORDER BY external_id"
)
_LINK = text(
    "INSERT INTO external_identities (employee_id, system, external_id) VALUES (:id, :system, :external_id) "
    "ON CONFLICT (system, external_id) DO NOTHING"
)
_OWNER = text("SELECT employee_id FROM external_identities WHERE system = :system AND external_id = :external_id")
_DELETE_RESPONSIBLES = text("DELETE FROM trip_responsibles WHERE trip_id = :trip_id")
_INSERT_RESPONSIBLE = text(
    "INSERT INTO trip_responsibles (trip_id, employee_id, role) VALUES (:trip_id, :employee_id, :role) "
    "ON CONFLICT ON CONSTRAINT uq_trip_responsibles DO NOTHING"
)


class SqlEmployees:
    """Реализация EmployeeRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def find_by_external_id(self, system: IdentitySystem, external_id: str) -> Employee | None:
        """Сотрудник по ID во внешней системе."""
        parameters = {"system": system.value, "external_id": external_id}
        row = (await self._connection.execute(_FIND_BY_EXTERNAL, parameters)).first()
        return None if row is None else await self._employee(row)

    async def get(self, employee_id: UUID) -> Employee | None:
        """Сотрудник по внутреннему ID."""
        row = (await self._connection.execute(_GET, {"id": employee_id})).first()
        return None if row is None else await self._employee(row)

    async def find_by_tabn(self, tabn_hash: str) -> Employee | None:
        """Сотрудник по хэшу табельного номера; номер заблокирован до конца транзакции, даже если карточки ещё нет."""
        await self._connection.execute(_LOCK_TABN, {"tabn_hash": tabn_hash})
        row = (await self._connection.execute(_FIND_BY_TABN, {"tabn_hash": tabn_hash})).first()
        return None if row is None else await self._employee(row)

    async def upsert_card(self, card: EmployeeCard) -> UUID:
        """Создаёт или обновляет карточку по хэшу табельного номера и возвращает её id."""
        parameters = {
            "tabn_hash": card.tabn_hash,
            "tabn": card.tabn,
            "full_name": card.full_name,
            "email": card.email,
            "phone": card.phone,
        }
        row = (await self._connection.execute(_UPSERT, parameters)).first()
        if row is None:  # карточка псевдонимизирована: обновление пропущено условием WHERE
            row = (await self._connection.execute(_ID_BY_TABN, {"tabn_hash": card.tabn_hash})).one()
        employee_id: UUID = row.id
        return employee_id

    async def save_employment(self, employee_id: UUID, employment: Employment) -> None:
        """Должность и признак «работает» из последнего события TMS."""
        parameters = {
            "id": employee_id,
            "position_code": employment.position_code,
            "position_title": employment.position_title,
            "active": employment.active,
            "version": employment.version,
        }
        await self._connection.execute(_SAVE_EMPLOYMENT, parameters)

    async def external_ids(self, employee_id: UUID, system: IdentitySystem) -> Sequence[str]:
        """ID сотрудника во внешней системе."""
        rows = await self._connection.execute(_EXTERNAL_IDS, {"id": employee_id, "system": system.value})
        return [row.external_id for row in rows]

    async def link_identity(self, employee_id: UUID, system: IdentitySystem, external_id: str) -> UUID:
        """Связывает внешний ID, если он свободен; возвращает владельца (может быть другой сотрудник)."""
        parameters = {"id": employee_id, "system": system.value, "external_id": external_id}
        await self._connection.execute(_LINK, parameters)
        owner: UUID = (await self._connection.execute(_OWNER, parameters)).one().employee_id
        return owner

    async def _employee(self, row: Row[Any]) -> Employee:
        identities = await self._connection.execute(_IDENTITIES, {"id": row.id})
        return Employee(
            id=row.id,
            tabn_hash=row.tabn_hash,
            full_name=row.full_name,
            email=row.email,
            phone=row.phone,
            supervisor_id=row.supervisor_id,
            active=row.active,
            identities=tuple(ExternalIdentity(IdentitySystem(item.system), item.external_id) for item in identities),
            pseudonymized_at=row.pseudonymized_at,
            muted_channels=frozenset(Channel(channel) for channel in row.muted_channels),
            tms_version=row.tms_version,
        )


class SqlTripResponsibles:
    """Реализация TripResponsibleRepository: список заменяется целиком последним снимком TMS."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def replace(self, trip_id: UUID, responsibles: Sequence[Responsible]) -> None:
        """Удаляет прежний список рейса и пишет новый в текущей транзакции."""
        await self._connection.execute(_DELETE_RESPONSIBLES, {"trip_id": trip_id})
        if not responsibles:
            return
        rows = [{"trip_id": trip_id, "employee_id": item.employee_id, "role": item.role.value} for item in responsibles]
        await self._connection.execute(_INSERT_RESPONSIBLE, rows)
