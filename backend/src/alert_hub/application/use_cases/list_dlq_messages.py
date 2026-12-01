"""Список DLQ для дежурного: GET /api/v1/dlq/messages (AGENTS 4, п. 29)."""

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory, DlqRecord, DlqStatus
from alert_hub.application.ports.pages import Page, PageRequest


class ListDlqMessages:
    """Сообщения DLQ от новых к старым с фильтром по состоянию."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, status: DlqStatus | None, page: PageRequest) -> Page[DlqRecord]:
        """Страница сообщений; status = None — все."""
        async with self._unit_of_work() as store:
            return await store.dlq.list_messages(status, page)
