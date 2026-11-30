"""GET /alerts: страница алертов по фильтрам (ТЗ 7.1)."""

from alert_hub.application.ports.alert_queries import AlertFilter, AlertQueries
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.models.alert import Alert


class ListAlerts:
    """Список алертов от новых к старым."""

    def __init__(self, queries: AlertQueries) -> None:
        self._queries = queries

    async def execute(self, alert_filter: AlertFilter, page: PageRequest) -> Page[Alert]:
        """Страница по фильтру; next_cursor = None — дальше ничего нет."""
        return await self._queries.list_alerts(alert_filter, page)
