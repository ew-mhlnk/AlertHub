"""Сотрудники в консоли: поиск, отключение каналов, привязка ID во внешних системах (ТЗ 5.9; FR-50, FR-51).

Каждое изменение пишется в AuditLog той же транзакцией. Персональные данные в AuditLog не попадают: только ID.
"""

from collections.abc import Sequence
from uuid import UUID

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.console_admin import (
    ConsoleUnitOfWorkFactory,
    EmployeeNotFoundError,
    EmployeeQuery,
    IdentityTakenError,
    TmsPosition,
)
from alert_hub.application.ports.pages import Page
from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.journal.timeline import Actor
from alert_hub.domain.models.enums import Channel, IdentitySystem

logger = structlog.get_logger(__name__)


class ListEmployees:
    """Поиск сотрудников для консоли."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, query: EmployeeQuery) -> Page[Employee]:
        """Страница сотрудников."""
        async with self._unit_of_work() as store:
            return await store.employee_admin.search(query)


class ListPositions:
    """Должности TMS для выбора в роли (D-16)."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self) -> Sequence[TmsPosition]:
        """Все должности, на которых сейчас кто-то работает."""
        async with self._unit_of_work() as store:
            return await store.employee_admin.positions()


class SetEmployeeChannels:
    """Отключает сотруднику каналы: по ним уведомления не идут, срабатывает резервный канал (FR-51)."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, employee_id: UUID, muted: frozenset[Channel], reason: str, actor: Actor) -> Employee:
        """Ошибка: EmployeeNotFoundError (404)."""
        async with self._unit_of_work() as store:
            if not await store.employee_admin.set_muted_channels(employee_id, muted):
                raise EmployeeNotFoundError("Сотрудник не найден")
            details = (("muted_channels", ",".join(sorted(channel.value for channel in muted)) or "—"),)
            record = AuditRecord(actor, "employee.channels_changed", "employee", str(employee_id), reason, details)
            await store.audit.append(record)
            employee = await store.employee_admin.get(employee_id)
            await store.commit()
        logger.info("employee_channels_changed", employee_id=str(employee_id), muted=len(muted))
        return _found(employee)


class LinkEmployeeIdentity:
    """Привязывает ID сотрудника во внешней системе (Telegram chat_id, Viber id, ID в TruckOffice)."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, employee_id: UUID, system: IdentitySystem, external_id: str, actor: Actor) -> Employee:
        """Ошибки: EmployeeNotFoundError (404), IdentityTakenError (409)."""
        async with self._unit_of_work() as store:
            if await store.employee_admin.get(employee_id) is None:
                raise EmployeeNotFoundError("Сотрудник не найден")
            owner = await store.employee_admin.link_identity(employee_id, system, external_id)
            if owner != employee_id:
                raise IdentityTakenError("Этот ID уже привязан к другому сотруднику")
            details = (("system", system.value),)
            await store.audit.append(AuditRecord(actor, "employee.identity_linked", "employee", str(employee_id),
                                                 details=details))  # fmt: skip
            employee = await store.employee_admin.get(employee_id)
            await store.commit()
        logger.info("employee_identity_linked", employee_id=str(employee_id), system=system.value)
        return _found(employee)


class UnlinkEmployeeIdentity:
    """Отвязывает ID сотрудника в системе: один ошибочный (дубль табельного номера, TECH-EMPLOYEE) или все сразу."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(
        self, employee_id: UUID, system: IdentitySystem, actor: Actor, external_id: str | None = None
    ) -> Employee:
        """external_id = None — все ID в системе. Ошибка: EmployeeNotFoundError (404) — нет сотрудника или такого ID."""
        async with self._unit_of_work() as store:
            if await store.employee_admin.get(employee_id) is None:
                raise EmployeeNotFoundError("Сотрудник не найден")
            removed = await store.employee_admin.unlink_identity(employee_id, system, external_id)
            if external_id is not None and removed == 0:
                raise EmployeeNotFoundError("У сотрудника нет такого ID в этой системе")
            details = (("system", system.value), ("removed", str(removed)))
            await store.audit.append(AuditRecord(actor, "employee.identity_unlinked", "employee", str(employee_id),
                                                 details=details))  # fmt: skip
            employee = await store.employee_admin.get(employee_id)
            await store.commit()
        logger.info("employee_identity_unlinked", employee_id=str(employee_id), system=system.value)
        return _found(employee)


def _found(employee: Employee | None) -> Employee:
    if employee is None:
        raise EmployeeNotFoundError("Сотрудник не найден")
    return employee
