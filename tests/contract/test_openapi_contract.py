"""OpenAPI Alert Hub (ТЗ 7.1, 7.2; D-2, D-6): спецификация валидна и покрывает все эндпоинты."""

from collections.abc import Iterator
from typing import Any

import pytest
from openapi_spec_validator import validate

from alert_hub.api.app import create_app
from helpers.contracts import CONTRACTS_DIR, load_openapi

HTTP_METHODS = ("get", "post", "put", "delete", "patch")

REQUIRED_OPERATIONS = {
    # ТЗ 7.1
    ("post", "/api/v1/events"),
    ("post", "/api/v1/checks/trip"),
    ("get", "/api/v1/alerts"),
    ("get", "/api/v1/alerts/{alert_id}"),
    ("get", "/api/v1/alerts/{alert_id}/evidence"),
    ("get", "/api/v1/alerts/{alert_id}/timeline"),
    ("post", "/api/v1/alerts/{alert_id}/reactions"),
    ("get", "/api/v1/employees/{employee_id}/alerts"),
    ("get", "/api/v1/webhooks/subscriptions"),
    ("post", "/api/v1/webhooks/subscriptions"),
    ("delete", "/api/v1/webhooks/subscriptions/{subscription_id}"),
    ("get", "/api/v1/directories/{name}"),
    ("put", "/api/v1/directories/{name}"),
    ("get", "/health"),
    # D-6
    ("get", "/health/live"),
    ("get", "/health/ready"),
    # D-2
    ("get", "/api/v1/reaction-links/{token}"),
    ("post", "/api/v1/reaction-links/{token}/reactions"),
    ("post", "/api/v1/integrations/telegram/updates"),
    ("post", "/api/v1/integrations/viber/callback"),
    ("post", "/api/v1/alerts/{alert_id}/close"),
    ("put", "/api/v1/units/{unit_id}/maintenance"),
    ("get", "/api/v1/dlq/messages"),
    ("post", "/api/v1/dlq/messages/{dlq_message_id}/replay"),
    ("post", "/api/v1/dlq/messages/{dlq_message_id}/discard"),
    ("get", "/api/v1/api-clients"),
    ("post", "/api/v1/api-clients"),
    ("post", "/api/v1/alerts/{alert_id}/assignments/{assignment_id}/resend"),
}


def _operations() -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, item in load_openapi()["paths"].items():
        for method in HTTP_METHODS:
            if method in item:
                yield method, path, item[method]


def test_spec_is_valid_openapi_3_1() -> None:
    validate(load_openapi(), base_uri=(CONTRACTS_DIR / "openapi.yaml").as_uri())


def test_all_required_operations_are_described() -> None:
    described = {(method, path) for method, path, _ in _operations()}
    assert REQUIRED_OPERATIONS - described == set()


def test_operation_ids_are_unique() -> None:
    operation_ids = [operation["operationId"] for _, _, operation in _operations()]
    assert len(operation_ids) == len(set(operation_ids))


@pytest.mark.parametrize(("method", "path"), sorted(REQUIRED_OPERATIONS))
def test_authenticated_operations_declare_scope(method: str, path: str) -> None:
    operation = load_openapi()["paths"][path][method]
    is_public = operation.get("security") == []
    assert is_public or "x-scope" in operation, f"{method.upper()} {path}: нет x-scope"


def test_every_post_accepts_idempotency_key_except_inbound_callbacks() -> None:
    # 7.2: все POST принимают Idempotency-Key. Telegram и Viber шлют свои форматы и ключ не передают.
    callbacks = {"/api/v1/integrations/telegram/updates", "/api/v1/integrations/viber/callback"}
    for method, path, operation in _operations():
        if method != "post" or path in callbacks:
            continue
        references = [parameter.get("$ref") for parameter in operation.get("parameters", [])]
        assert "#/components/parameters/IdempotencyKey" in references, path


def test_errors_use_common_error_schema() -> None:
    for name, response in load_openapi()["components"]["responses"].items():
        schema_ref = response["content"]["application/json"]["schema"]["$ref"]
        assert schema_ref == "#/components/schemas/Error", name


def test_implemented_routes_are_described_in_contract() -> None:
    # Код не должен расходиться с контрактом: каждый реализованный маршрут есть в openapi.yaml.
    described = {(method, path) for method, path, _ in _operations()}
    app = create_app(probes=(), health_timeout_sec=1.0)
    implemented = {
        (method.lower(), route.path)
        for route in app.routes
        for method in getattr(route, "methods", set())
        if method != "HEAD"
    }
    assert implemented - described == set()
