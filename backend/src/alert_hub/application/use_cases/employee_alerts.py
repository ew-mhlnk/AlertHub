"""«Мои алерты» для личного кабинета и других приложений: список, счётчик, карточка (ТЗ 7.1; AGENTS 4, п. 21; D-19)."""

from dataclasses import dataclass
from uuid import UUID

from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.employee_alerts import EmployeeAlert, EmployeeAlertCounts, EmployeeAlertQueries
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.errors import AlertNotFoundError, IdentitySystemMismatchError
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.enums import IdentitySystem


class EmployeeNotFoundError(Exception):
    """Сотрудника с таким ID во внешней системе нет: ответ 404."""


@dataclass(frozen=True, slots=True)
class EmployeeRequest:
    """Кто спрашивает и про какого сотрудника (ID во внешней системе)."""

    caller: Caller
    system: IdentitySystem
    external_id: str


class EmployeeAlerts:
    """Алерты, где сотрудник — получатель.

    Общие ошибки: IdentitySystemMismatchError (403) — чужая система; EmployeeNotFoundError (404). Права
    проверяются до поиска: иначе по 404/403 можно было бы перебором узнать, какие ID существуют.
    """

    def __init__(self, queries: EmployeeAlertQueries) -> None:
        self._queries = queries

    async def page(
        self, request: EmployeeRequest, statuses: frozenset[AssignmentStatus], page: PageRequest
    ) -> Page[EmployeeAlert]:
        """Страница от новых к старым."""
        return await self._queries.employee_alerts(await self._reader(request), statuses, page)

    async def counts(self, request: EmployeeRequest) -> EmployeeAlertCounts:
        """Счётчик для шапки."""
        return await self._queries.employee_counts(await self._reader(request))

    async def show(self, request: EmployeeRequest, alert_id: UUID) -> EmployeeAlert:
        """Карточка. Чужой алерт — AlertNotFoundError (404), как и несуществующий."""
        found = await self._queries.employee_alert(await self._reader(request), alert_id)
        if found is None:
            raise AlertNotFoundError(f"Алерт {alert_id} не найден")
        return found

    async def mark_opened(self, request: EmployeeRequest, alert_id: UUID) -> None:
        """Отметка «открыл». Это действие сотрудника, поэтому нужны права на его реакции, а не на чтение."""
        if not request.caller.may_act_for(request.system):
            raise IdentitySystemMismatchError("Клиент действует только от имени сотрудников своей системы")
        if not await self._queries.mark_opened(await self._find(request), alert_id):
            raise AlertNotFoundError(f"Алерт {alert_id} не найден")

    async def _reader(self, request: EmployeeRequest) -> UUID:
        if not request.caller.may_read_alerts_of(request.system):
            raise IdentitySystemMismatchError("Клиент видит алерты только сотрудников своей системы")
        return await self._find(request)

    async def _find(self, request: EmployeeRequest) -> UUID:
        employee_id = await self._queries.find_employee(request.system, request.external_id)
        if employee_id is None:
            raise EmployeeNotFoundError("Сотрудник не найден")
        return employee_id
