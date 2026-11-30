"""GET /alerts/{id}/timeline: журнал алерта, только добавление (ТЗ 7.1, 6.2)."""

from uuid import UUID

from alert_hub.application.ports.alert_queries import AlertQueries
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.alerts.errors import AlertNotFoundError
from alert_hub.domain.journal.timeline import TimelineEntry


class ShowAlertTimeline:
    """Журнал алерта по времени записи."""

    def __init__(self, queries: AlertQueries) -> None:
        self._queries = queries

    async def execute(self, alert_id: UUID, page: PageRequest) -> Page[TimelineEntry]:
        """Ошибка: AlertNotFoundError (404) — чтобы пустой журнал не путали с несуществующим алертом."""
        if await self._queries.get_view(alert_id) is None:
            raise AlertNotFoundError(f"Алерт {alert_id} не найден")
        return await self._queries.timeline(alert_id, page)
