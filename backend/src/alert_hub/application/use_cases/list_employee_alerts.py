"""GET /employees/{id}/alerts: «мои алерты» для встраивания в приложения (ТЗ 7.1; AGENTS 4, п. 21)."""

from dataclasses import dataclass

from alert_hub.application.ports.alert_queries import AlertQueries
from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.errors import IdentitySystemMismatchError
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import IdentitySystem


class EmployeeNotFoundError(Exception):
    """Сотрудника с таким ID во внешней системе нет: ответ 404."""


@dataclass(frozen=True, slots=True)
class EmployeeAlertsRequest:
    """Кто спрашивает, про какого сотрудника (ID во внешней системе), фильтр статусов и страница."""

    caller: Caller
    system: IdentitySystem
    external_id: str
    statuses: frozenset[AssignmentStatus]
    page: PageRequest


class ListEmployeeAlerts:
    """Алерты, где сотрудник — получатель."""

    def __init__(self, queries: AlertQueries) -> None:
        self._queries = queries

    async def execute(self, request: EmployeeAlertsRequest) -> Page[Alert]:
        """Ошибки: IdentitySystemMismatchError (403) — чужая система без alerts:read:all; EmployeeNotFoundError (404).

        Права проверяются до поиска: иначе по 404/403 можно было бы перебором узнать, какие ID существуют.
        """
        if not request.caller.may_read_alerts_of(request.system):
            raise IdentitySystemMismatchError("Клиент видит алерты только сотрудников своей системы")
        employee_id = await self._queries.find_employee(request.system, request.external_id)
        if employee_id is None:
            raise EmployeeNotFoundError("Сотрудник не найден")
        return await self._queries.employee_alerts(employee_id, request.statuses, request.page)
