"""Права операций в коде совпадают с контрактом: x-scope и x-console-roles (ТЗ 7.2; AGENTS 4, п. 21).

Плюс каждая реализованная защищённая операция без учётных данных отвечает 401 — ни одна не открыта случайно.
"""

from typing import Any

import httpx
from fastapi.routing import APIRoute

from alert_hub.api.access_rules import ACCESS_RULES
from alert_hub.api.app import create_app
from helpers.contracts import load_openapi
from helpers.notification_stack import NotificationScene

HTTP_METHODS = ("get", "post", "put", "delete", "patch")
ANY_UUID = "00000000-0000-0000-0000-000000000000"


def _contract_operations() -> dict[str, dict[str, Any]]:
    operations = {}
    for path_item in load_openapi()["paths"].values():
        for method in HTTP_METHODS:
            operation = path_item.get(method)
            if operation is not None and "x-scope" in operation:
                operations[operation["operationId"]] = operation
    return operations


def test_access_rules_mirror_contract() -> None:
    operations = _contract_operations()
    assert set(ACCESS_RULES) == set(operations)
    for operation_id, operation in operations.items():
        access = ACCESS_RULES[operation_id]
        assert access.scope == operation["x-scope"], operation_id
        roles = {role.value for role in access.console_roles}
        assert roles == set(operation.get("x-console-roles", [])), operation_id


async def test_every_protected_route_requires_credentials() -> None:
    app = create_app(probes=(), health_timeout_sec=0.5, services=NotificationScene().services())
    routes = [route for route in app.routes if isinstance(route, APIRoute) and route.operation_id in ACCESS_RULES]
    assert routes, "Ни одной защищённой операции не подключено"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for route in routes:
            path = route.path.replace("{", "").replace("}", "")
            for method in route.methods:
                response = await client.request(
                    method, path.replace("alert_id", "00000000-0000-0000-0000-000000000000")
                )
                assert response.status_code == 401, (method, route.path, response.status_code)
