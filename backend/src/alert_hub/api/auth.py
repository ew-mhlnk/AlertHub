"""Проверка ключа клиента API и scope операции (ТЗ 7.2; AGENTS 4, п. 21).

Вход пользователей консоли по OIDC подключается на этапе 7 вместе с ролями консоли; до этого
операции консоли выполняются ключом API с нужным scope.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Header, Request

from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.application.use_cases.authenticate_api_client import AuthenticateApiClient

API_KEY_HEADER = "X-Api-Key"


def require_scope(scope: str) -> Callable[..., Awaitable[ApiClient]]:
    """Зависимость FastAPI: клиент с этим scope или ошибка 401/403 в формате Error."""

    async def dependency(request: Request, x_api_key: Annotated[str | None, Header()] = None) -> ApiClient:
        authenticate: AuthenticateApiClient = request.app.state.services.authenticate
        return await authenticate.execute(x_api_key, scope)

    return dependency
