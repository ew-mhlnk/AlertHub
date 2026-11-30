"""Порт клиентов API: кто вызывает /api/v1 и что ему разрешено (ТЗ 7.2; AGENTS 4, п. 21)."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from alert_hub.domain.models.enums import IdentitySystem


@dataclass(frozen=True, slots=True)
class ApiClient:
    """Клиент API. identity_system — от имени сотрудников какой системы он может присылать реакции (п. 21)."""

    id: UUID
    name: str
    scopes: frozenset[str]
    identity_system: IdentitySystem | None


class ApiClientDirectory(Protocol):
    """Поиск клиента по хэшу ключа: сам ключ в БД не хранится (ТЗ 6.2; AGENTS 3, п. 8)."""

    async def find_active_by_key_hash(self, key_hash: str) -> ApiClient | None:
        """Активный клиент с этим ключом или None."""
        ...
