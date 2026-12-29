"""Проверка ключа клиента API и его права на действие (ТЗ 7.2; AGENTS 4, п. 21; 9.4).

Ключ ищется по HMAC-хэшу: сам ключ в БД не хранится, а поиск по хэшу — сравнение без утечки по времени
на стороне приложения (строка ищется индексом, а не перебором с ранним выходом).
"""

from alert_hub.application.ports.api_clients import ApiClientDirectory
from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.domain.journal.timeline import Actor, ActorType

READ_ALL_SCOPE = "alerts:read:all"
"""Scope «видеть алерты сотрудников любой системы» (AGENTS 4, п. 21)."""


READ_SCOPE = "alerts:read"
READ_OWN_SCOPE = "alerts:read:own"
"""Только «мои алерты» сотрудников своей системы: личный кабинет (D-19). alerts:read его включает."""


class UnauthenticatedError(Exception):
    """Нет учётных данных, они неверны или клиент выключен: ответ 401."""


class ScopeMissingError(Exception):
    """У клиента нет нужного scope (у пользователя консоли — нужной роли): ответ 403."""


class AuthenticateApiClient:
    """Возвращает автора запроса, если ключ верный и scope есть."""

    def __init__(self, directory: ApiClientDirectory, tokens: TokenHasher) -> None:
        self._directory = directory
        self._tokens = tokens

    async def execute(self, api_key: str | None, scope: str) -> Caller:
        """Ошибки: UnauthenticatedError (401), ScopeMissingError (403)."""
        if not api_key:
            raise UnauthenticatedError("Нужен заголовок X-Api-Key или Authorization: Bearer")
        client = await self._directory.find_active_by_key_hash(self._tokens.hash(api_key))
        if client is None:
            raise UnauthenticatedError("Ключ API не принят")
        if scope not in client.scopes and not _implied(scope, client.scopes):
            raise ScopeMissingError(f"Нужен scope {scope}")
        reads_all = READ_ALL_SCOPE in client.scopes
        return Caller(
            Actor(ActorType.API_CLIENT, str(client.id)), client.identity_system, reads_all_employees=reads_all
        )


def _implied(scope: str, granted: frozenset[str]) -> bool:
    return scope == READ_OWN_SCOPE and READ_SCOPE in granted
