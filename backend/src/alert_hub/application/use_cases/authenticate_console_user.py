"""Проверка входа пользователя консоли по токену OIDC и его роли (AGENTS 1; 4, п. 21).

Консоль — обычный клиент /api/v1: права проверяются здесь же, по той же операции, что и для ключей API.
Какие роли допускает операция, записано в contracts/openapi.yaml (x-console-roles) и api/access_rules.py.
"""

from collections.abc import Collection

from alert_hub.application.ports.callers import Caller
from alert_hub.application.ports.console_admin import ConsoleAccess
from alert_hub.application.ports.console_tokens import ConsoleTokenVerifier, ConsoleUser, InvalidConsoleTokenError
from alert_hub.application.use_cases.authenticate_api_client import ScopeMissingError, UnauthenticatedError
from alert_hub.domain.identity.console_roles import ConsoleRole
from alert_hub.domain.journal.timeline import Actor, ActorType


class AuthenticateConsoleUser:
    """Возвращает автора запроса, если токен верный и у пользователя есть одна из ролей операции."""

    def __init__(self, verifier: ConsoleTokenVerifier | None, access: ConsoleAccess | None = None) -> None:
        """verifier = None — вход консоли не настроен (нет ALERTHUB_OIDC_ISSUER): любой токен отклоняется.

        access — роли, выданные в консоли (раздел «Доступ»); None — действуют только роли из токена SSO.
        """
        self._verifier = verifier
        self._access = access

    async def user(self, token: str) -> ConsoleUser:
        """Пользователь с действующими ролями. Ошибка: UnauthenticatedError (401)."""
        if self._verifier is None:
            raise UnauthenticatedError("Вход консоли по OIDC не настроен")
        try:
            user = await self._verifier.verify(token)
        except InvalidConsoleTokenError as error:
            raise UnauthenticatedError(f"Токен входа не принят: {error}") from error
        if self._access is None:
            return user
        roles = await self._access.effective_roles(user.subject, user.name, user.roles)
        return ConsoleUser(user.subject, roles, user.name)

    async def execute(self, token: str, allowed_roles: Collection[ConsoleRole]) -> Caller:
        """Ошибки: UnauthenticatedError (401), ScopeMissingError (403)."""
        user = await self.user(token)
        if not user.roles & frozenset(allowed_roles):
            raise ScopeMissingError("У пользователя консоли нет роли для этой операции")
        # Оператор — сотрудник компании, реакцию за получателя подтверждает в любой системе (Caller).
        operator = ConsoleRole.OPERATOR in user.roles
        # Консоль — внутренний инструмент: «мои алерты» любого сотрудника видны любой роли с правом чтения.
        return Caller(Actor(ActorType.USER, user.subject), None, acts_for_any_system=operator, reads_all_employees=True)
