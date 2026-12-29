"""Пустые выборки алертов для сценариев API, где чтение не проверяется (чтение — в интеграционных тестах на БД)."""

from uuid import UUID

from alert_hub.application.ports.alert_queries import AlertFilter, AlertListItem, AlertView, EvidenceRecord
from alert_hub.application.ports.employee_alerts import EmployeeAlert, EmployeeAlertCounts
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.statuses import AssignmentStatus
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.models.enums import IdentitySystem


class EmptyAlertQueries:
    """AlertQueries без данных: списки пустые, карточек и сотрудников нет."""

    async def list_alerts(self, alert_filter: AlertFilter, page: PageRequest) -> Page[AlertListItem]:
        return Page((), None)

    async def get_view(self, alert_id: UUID) -> AlertView | None:
        return None

    async def evidence(self, alert_id: UUID) -> EvidenceRecord | None:
        return None

    async def timeline(self, alert_id: UUID, page: PageRequest) -> Page[TimelineEntry]:
        return Page((), None)

    async def employee_alerts(
        self, employee_id: UUID, statuses: frozenset[AssignmentStatus], page: PageRequest
    ) -> Page[EmployeeAlert]:
        return Page((), None)

    async def employee_alert(self, employee_id: UUID, alert_id: UUID) -> EmployeeAlert | None:
        return None

    async def employee_counts(self, employee_id: UUID) -> EmployeeAlertCounts:
        return EmployeeAlertCounts(0, 0, 0)

    async def mark_opened(self, employee_id: UUID, alert_id: UUID) -> bool:
        return False

    async def find_employee(self, system: IdentitySystem, external_id: str) -> UUID | None:
        return None
