"""Порт проверки токена входа в консоль (OIDC, AGENTS 1; 4, п. 21)."""

from dataclasses import dataclass
from typing import Protocol

from alert_hub.domain.identity.console_roles import ConsoleRole


class InvalidConsoleTokenError(Exception):
    """Токен не прошёл проверку: подпись, издатель, получатель или срок действия."""


@dataclass(frozen=True, slots=True)
class ConsoleUser:
    """Пользователь консоли из проверенного токена. subject — ID в корпоративном SSO, без персональных данных."""

    subject: str
    roles: frozenset[ConsoleRole]
    name: str | None = None
    """Имя для списка пользователей консоли (claim name), если IdP его передаёт."""


class ConsoleTokenVerifier(Protocol):
    """Проверяет access_token корпоративного SSO."""

    async def verify(self, token: str) -> ConsoleUser:
        """Пользователь из токена; ошибка — InvalidConsoleTokenError."""
        ...
