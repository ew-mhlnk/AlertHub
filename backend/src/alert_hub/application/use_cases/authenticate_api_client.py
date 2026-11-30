"""Проверка ключа клиента API и его права на действие (ТЗ 7.2; AGENTS 4, п. 21; 9.4).

Ключ ищется по HMAC-хэшу: сам ключ в БД не хранится, а поиск по хэшу — сравнение без утечки по времени
на стороне приложения (строка ищется индексом, а не перебором с ранним выходом).
"""

from alert_hub.application.ports.api_clients import ApiClient, ApiClientDirectory
from alert_hub.application.ports.tokens import TokenHasher


class UnauthenticatedError(Exception):
    """Нет ключа, ключ неизвестен или клиент выключен: ответ 401."""


class ScopeMissingError(Exception):
    """У клиента нет нужного scope: ответ 403."""


class AuthenticateApiClient:
    """Возвращает клиента, если ключ верный и scope есть."""

    def __init__(self, directory: ApiClientDirectory, tokens: TokenHasher) -> None:
        self._directory = directory
        self._tokens = tokens

    async def execute(self, api_key: str | None, scope: str) -> ApiClient:
        """Ошибки: UnauthenticatedError (401), ScopeMissingError (403)."""
        if not api_key:
            raise UnauthenticatedError("Нужен заголовок X-Api-Key")
        client = await self._directory.find_active_by_key_hash(self._tokens.hash(api_key))
        if client is None:
            raise UnauthenticatedError("Ключ API не принят")
        if scope not in client.scopes:
            raise ScopeMissingError(f"Нужен scope {scope}")
        return client
