"""PostgreSQL: клиенты API по хэшу ключа (ТЗ 6.1, 7.2; AGENTS 3, п. 8; 4, п. 21)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.domain.models.enums import IdentitySystem

_FIND = text("SELECT id, name, scopes, identity_system FROM api_clients WHERE key_hash = :key_hash AND active")


class SqlApiClients:
    """Реализация ApiClientDirectory: короткое соединение на каждый запрос."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def find_active_by_key_hash(self, key_hash: str) -> ApiClient | None:
        """Активный клиент с этим ключом или None."""
        async with self._engine.connect() as connection:
            row = (await connection.execute(_FIND, {"key_hash": key_hash})).first()
        if row is None:
            return None
        system = None if row.identity_system is None else IdentitySystem(row.identity_system)
        return ApiClient(row.id, row.name, frozenset(row.scopes), system)
