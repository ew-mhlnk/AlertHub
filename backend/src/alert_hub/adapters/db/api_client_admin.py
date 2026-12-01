"""PostgreSQL: клиенты API в админке — список, выдача, отключение (ТЗ 7.2; AGENTS 3, п. 8; 4, п. 21)."""

from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.paging import cursor_values, page_of
from alert_hub.application.ports.admin import ApiClientRecord, NewApiClient
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.domain.models.enums import IdentitySystem

_COLUMNS = "id, name, scopes, identity_system, active, created_at"
_LIST = text(
    f"SELECT {_COLUMNS} FROM api_clients WHERE CAST(:after_at AS timestamptz) IS NULL "
    "OR (created_at, id) < (CAST(:after_at AS timestamptz), :after_id) ORDER BY created_at DESC, id DESC LIMIT :limit"
)
_CREATE = text(
    "INSERT INTO api_clients (name, key_hash, scopes, identity_system) "
    f"VALUES (:name, :key_hash, :scopes, :identity_system) RETURNING {_COLUMNS}"
)
_DEACTIVATE = text(f"UPDATE api_clients SET active = false WHERE id = :id RETURNING {_COLUMNS}")


class SqlApiClientAdmin:
    """Реализация ApiClientAdmin в транзакции админ-действия."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def list_clients(self, page: PageRequest) -> Page[ApiClientRecord]:
        """Клиенты от новых к старым."""
        rows = (await self._connection.execute(_LIST, cursor_values(page))).all()
        return page_of([_client(row) for row in rows], page, lambda client: (client.created_at, client.id))

    async def create(self, client: NewApiClient, key_hash: str) -> ApiClientRecord:
        """Заводит активного клиента."""
        values = {
            "name": client.name,
            "key_hash": key_hash,
            "scopes": sorted(client.scopes),
            "identity_system": None if client.identity_system is None else client.identity_system.value,
        }
        return _client((await self._connection.execute(_CREATE, values)).one())

    async def deactivate(self, client_id: UUID) -> ApiClientRecord | None:
        """Отключает клиента; None — клиента нет."""
        row = (await self._connection.execute(_DEACTIVATE, {"id": client_id})).first()
        return None if row is None else _client(row)


def _client(row: Row[Any]) -> ApiClientRecord:
    system = None if row.identity_system is None else IdentitySystem(row.identity_system)
    return ApiClientRecord(row.id, row.name, frozenset(row.scopes), system, row.active, row.created_at)
