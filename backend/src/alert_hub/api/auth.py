"""Проверка автора запроса и его прав на операцию (ТЗ 7.2; AGENTS 1; 4, пп. 21, 25).

Два способа войти: ключ клиента API (X-Api-Key, права — scope) и токен консоли (Authorization: Bearer,
права — роли). Для обоих действуют один лимит частоты и одна идемпотентность POST.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Header, Request

from alert_hub.api.access_rules import ACCESS_RULES, Access
from alert_hub.api.idempotency import claim_idempotency_key
from alert_hub.api.services import ApiServices
from alert_hub.application.ports.callers import Caller

API_KEY_HEADER = "X-Api-Key"
BEARER_PREFIX = "Bearer "


def require_access(operation_id: str) -> Callable[..., Awaitable[Caller]]:
    """Зависимость FastAPI для операции из contracts/openapi.yaml: автор с правами или ошибка 401/403/429.

    Порядок: кто это → есть ли права → не превышен ли лимит → (для POST) Idempotency-Key.
    """
    access = ACCESS_RULES[operation_id]

    async def dependency(
        request: Request,
        x_api_key: Annotated[str | None, Header()] = None,
        authorization: Annotated[str | None, Header()] = None,
    ) -> Caller:
        services: ApiServices = request.app.state.services
        caller = await _authenticate(services, access, x_api_key, authorization)
        await services.rate_limit.execute(caller.key)
        await claim_idempotency_key(request, caller.key, services.begin_idempotent)
        request.state.caller = caller
        return caller

    return dependency


async def _authenticate(
    services: ApiServices, access: Access, api_key: str | None, authorization: str | None
) -> Caller:
    # Токен консоли проверяется, только если передан именно Bearer; иначе — ключ API (как до этапа 7).
    if authorization is not None and authorization.startswith(BEARER_PREFIX):
        token = authorization.removeprefix(BEARER_PREFIX).strip()
        return await services.authenticate_console.execute(token, access.console_roles)
    return await services.authenticate.execute(api_key, access.scope)
