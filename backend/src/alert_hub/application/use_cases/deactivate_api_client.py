"""Отключение клиента API: DELETE /api/v1/api-clients/{id} (ТЗ 7.2; AGENTS 4, п. 21).

Строка не удаляется: на клиента ссылаются AuditLog и журналы алертов. Ключ перестаёт приниматься сразу.
"""

from uuid import UUID

import structlog

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory, ApiClientNotFoundError
from alert_hub.application.ports.audit import AuditRecord
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)


class DeactivateApiClient:
    """Отключает клиента и пишет AuditLog."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, client_id: UUID, actor: Actor) -> None:
        """Нет клиента — ApiClientNotFoundError (404)."""
        async with self._unit_of_work() as store:
            if await store.api_clients.deactivate(client_id) is None:
                raise ApiClientNotFoundError("Клиент API не найден")
            await store.audit.append(AuditRecord(actor, "api_client.deactivated", "api_client", str(client_id)))
            await store.commit()
        logger.info("api_client_deactivated", client_id=str(client_id))
