"""GET /alerts/{id}: карточка алерта с получателями и их реакциями (ТЗ 7.1)."""

from uuid import UUID

from alert_hub.application.ports.alert_queries import AlertQueries, AlertView
from alert_hub.domain.alerts.errors import AlertNotFoundError


class ShowAlert:
    """Карточка алерта с получателями."""

    def __init__(self, queries: AlertQueries) -> None:
        self._queries = queries

    async def execute(self, alert_id: UUID) -> AlertView:
        """Ошибка: AlertNotFoundError (404)."""
        view = await self._queries.get_view(alert_id)
        if view is None:
            raise AlertNotFoundError(f"Алерт {alert_id} не найден")
        return view
