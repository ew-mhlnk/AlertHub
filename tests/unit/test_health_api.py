"""HTTP-эндпоинты health (ТЗ 7.1; D-6): коды ответов, формат и отсутствие внутренних деталей."""

import httpx
import pytest
from jsonschema import Draft202012Validator

from alert_hub.api.app import create_app
from helpers.contracts import load_openapi
from helpers.fakes import FakeProbe


def _client(broker_behaviour: str = "ok") -> httpx.AsyncClient:
    probes = (FakeProbe("database"), FakeProbe("broker", broker_behaviour), FakeProbe("cache"))
    app = create_app(probes=probes, health_timeout_sec=0.5)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _contract_validator(schema_name: str) -> Draft202012Validator:
    # Ответ сверяется со схемой из contracts/openapi.yaml, а не с моделью pydantic.
    openapi = load_openapi()
    schema = {"$ref": f"#/components/schemas/{schema_name}", "components": openapi["components"]}
    return Draft202012Validator(schema)


async def test_live_answers_without_checking_dependencies() -> None:
    async with _client(broker_behaviour="fail") as client:
        response = await client.get("/health/live")
    assert response.status_code == 200
    _contract_validator("HealthLive").validate(response.json())


@pytest.mark.parametrize("path", ["/health/ready", "/health"])
async def test_ready_is_200_when_everything_works(path: str) -> None:
    async with _client() as client:
        response = await client.get(path)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "broker": "ok", "cache": "ok"}}
    _contract_validator("HealthReady").validate(response.json())


async def test_ready_is_503_and_hides_error_details_when_broker_is_down() -> None:
    async with _client(broker_behaviour="fail") as client:
        response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["broker"] == "fail"
    assert "db.internal" not in response.text
    _contract_validator("HealthReady").validate(response.json())


async def test_trace_id_is_returned_and_unsafe_values_are_replaced() -> None:
    async with _client() as client:
        kept = await client.get("/health/live", headers={"X-Trace-Id": "abc12345-trace"})
        replaced = await client.get("/health/live", headers={"X-Trace-Id": "bad\nvalue"})
    assert kept.headers["X-Trace-Id"] == "abc12345-trace"
    assert replaced.headers["X-Trace-Id"] != "bad\nvalue"
    assert len(replaced.headers["X-Trace-Id"]) == 32
