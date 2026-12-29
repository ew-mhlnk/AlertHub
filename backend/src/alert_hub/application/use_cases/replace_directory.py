"""Замена справочника: PUT /api/v1/directories/{name} (FR-11; AGENTS 4, п. 22).

Порядок: проверка JSON Schema и связей между записями — до транзакции; затем под блокировкой строки ревизии
сверка If-Match, замена записей и DirectoryRevision с записями до и после. Изменение действует только на новые
алерты и задачи: открытые алерты хранят directory_revision, по которой созданы.
"""

import structlog

from alert_hub.application.ports.admin import AdminUnitOfWork, AdminUnitOfWorkFactory
from alert_hub.application.ports.directories import (
    DirectoryChange,
    DirectoryContent,
    DirectoryRevisionConflictError,
    DirectoryRevisionRecord,
    DirectorySchemas,
    InvalidDirectoryError,
)
from alert_hub.domain.directories.consistency import consistency_problems, urgent_problems
from alert_hub.domain.directories.names import DirectoryName
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)


class ReplaceDirectory:
    """Проверяет и сохраняет новую ревизию справочника."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory, schemas: DirectorySchemas) -> None:
        self._unit_of_work = unit_of_work
        self._schemas = schemas

    async def execute(self, change: DirectoryChange, actor: Actor) -> DirectoryContent:
        """Новая ревизия. Ошибки: InvalidDirectoryError (422), DirectoryRevisionConflictError и
        DirectoryInUseError (409)."""
        items = self._schemas.normalize(change.name, change.items)
        problems = consistency_problems(change.name, items)
        if problems:
            raise InvalidDirectoryError("Справочник не прошёл проверку", problems)
        async with self._unit_of_work() as store:
            head = await store.directories.head(change.name, lock=True)
            if head.revision != change.expected_revision:
                raise DirectoryRevisionConflictError(
                    f"Справочник уже изменён: текущая ревизия {head.revision}, в If-Match {change.expected_revision}"
                )
            before = await store.directories.items(change.name)
            await store.directories.replace(change.name, items)
            await _check_urgent(store, change.name)
            after = await store.directories.items(change.name)
            record = DirectoryRevisionRecord(change.name, head.revision + 1, actor, change.reason, before, after)
            new_head = await store.directories.record_revision(record)
            await store.commit()
        logger.info("directory_replaced", directory=change.name.value, revision=new_head.revision,
                    items=len(after))  # fmt: skip
        return DirectoryContent(new_head, after)


async def _check_urgent(store: AdminUnitOfWork, changed: DirectoryName) -> None:
    # Правило связывает два справочника, поэтому проверяется в той же транзакции, что и замена любого из них (D-17).
    if changed not in (DirectoryName.ALERT_TYPES, DirectoryName.RECIPIENT_RULES):
        return
    alert_types = await store.directories.items(DirectoryName.ALERT_TYPES)
    problems = urgent_problems(alert_types, await store.directories.items(DirectoryName.RECIPIENT_RULES))
    if problems:
        raise InvalidDirectoryError("Срочному алерту мало личного кабинета", problems)
