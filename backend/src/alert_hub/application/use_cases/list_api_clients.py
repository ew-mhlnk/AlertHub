"""Список клиентов API для администратора и аудитора: GET /api/v1/api-clients (ТЗ 7.2)."""

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory, ApiClientRecord
from alert_hub.application.ports.pages import Page, PageRequest


class ListApiClients:
    """Клиенты от новых к старым, без ключей."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, page: PageRequest) -> Page[ApiClientRecord]:
        """Страница клиентов."""
        async with self._unit_of_work() as store:
            return await store.api_clients.list_clients(page)
