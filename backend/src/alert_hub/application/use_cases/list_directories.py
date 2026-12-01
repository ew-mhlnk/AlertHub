"""Перечень справочников и их ревизий: GET /api/v1/directories (FR-11; AGENTS 4, п. 22)."""

from collections.abc import Sequence

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory
from alert_hub.application.ports.directories import DirectoryHead


class ListDirectories:
    """Ревизии всех справочников без записей."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self) -> Sequence[DirectoryHead]:
        """Справочники в порядке имени."""
        async with self._unit_of_work() as store:
            heads = await store.directories.heads()
        return sorted(heads, key=lambda head: head.name.value)
