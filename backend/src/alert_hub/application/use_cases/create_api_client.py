"""Выдача ключа API администратором: POST /api/v1/api-clients (ТЗ 7.2; AGENTS 3, п. 8; 4, п. 21).

Ключ создаётся здесь и показывается один раз в ответе; в БД пишется только его HMAC-хэш.
"""

import secrets
from dataclasses import dataclass

import structlog

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory, ApiClientRecord, NewApiClient
from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)

KEY_PREFIX = "ahk_"
KEY_BYTES = 32


@dataclass(frozen=True, slots=True)
class IssuedApiClient:
    """Новый клиент и его ключ (ключ больше нигде не хранится)."""

    client: ApiClientRecord
    api_key: str


class CreateApiClient:
    """Заводит клиента с ключом и пишет AuditLog (scopes — да, ключ — нет)."""

    def __init__(self, unit_of_work: AdminUnitOfWorkFactory, tokens: TokenHasher) -> None:
        self._unit_of_work = unit_of_work
        self._tokens = tokens

    async def execute(self, client: NewApiClient, actor: Actor) -> IssuedApiClient:
        """Создаёт клиента и возвращает ключ."""
        api_key = KEY_PREFIX + secrets.token_urlsafe(KEY_BYTES)
        async with self._unit_of_work() as store:
            created = await store.api_clients.create(client, self._tokens.hash(api_key))
            details = (("scopes", ",".join(sorted(client.scopes))), ("identity_system", str(client.identity_system)))
            await store.audit.append(AuditRecord(actor, "api_client.created", "api_client", str(created.id),
                                                 None, details))  # fmt: skip
            await store.commit()
        logger.info("api_client_created", client_id=str(created.id), scopes=sorted(client.scopes))
        return IssuedApiClient(created, api_key)
