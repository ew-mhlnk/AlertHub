"""Содержимое справочника: GET /api/v1/directories/{name} (FR-11; AGENTS 4, п. 22).

Ревизия и записи читаются в одной транзакции, поэтому ETag ответа точно соответствует его записям.
"""

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory
from alert_hub.application.ports.directories import DirectoryContent
from alert_hub.domain.directories.names import DirectoryName


class GetDirectory:
    """Ревизия и записи справочника."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, name: DirectoryName) -> DirectoryContent:
        """Записи в устойчивом порядке: повторное чтение без изменений даёт тот же ответ."""
        async with self._unit_of_work() as store:
            head = await store.directories.head(name)
            items = await store.directories.items(name)
        return DirectoryContent(head, items)
