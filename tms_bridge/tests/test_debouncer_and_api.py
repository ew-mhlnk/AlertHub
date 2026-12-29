"""Пауза перед отправкой, документы, готовность копии и настройки."""

from collections.abc import Mapping, Sequence
from datetime import datetime

import httpx
import oracledb
import pytest
from fastapi import FastAPI

from contracts import problems
from tms_bridge.api import build_router
from tms_bridge.debouncer import Debouncer
from tms_bridge.settings import ConfigurationError, Settings
from tms_bridge.status import BridgeStatus, Role
from tms_bridge.tms_rows import Row


def test_debouncer_waits_for_silence_but_not_forever() -> None:
    debouncer = Debouncer(quiet_sec=6, max_wait_sec=30)
    debouncer.touch("1", 0)
    debouncer.touch("1", 5)
    assert debouncer.take_due(10) == set()
    assert debouncer.waiting() == {"1"}
    assert debouncer.take_due(11) == {"1"}
    for second in range(20, 51, 5):
        debouncer.touch("1", second)
    assert debouncer.take_due(50) == {"1"}


class FakeDocuments:
    """Источник документов: один документ или сбой."""

    def __init__(self, is_down: bool = False) -> None:
        self.is_down = is_down

    async def documents(self, subjects: Mapping[str, int | None]) -> Sequence[Row]:
        if self.is_down:
            raise oracledb.OperationalError("DPY-4024: call timeout")
        until = datetime(2027, 1, 31)  # noqa: DTZ001 — местная дата TMS
        return [{"SUBJECT_KIND": "tractor", "SUBJECT_ID": subjects["tractor"], "DOCUMENT_TYPE": "Страховка",
                 "VALID_UNTIL": until, "WARN_DAYS": 10}]  # fmt: skip

    async def document_types(self) -> Sequence[Row]:
        if self.is_down:
            raise oracledb.OperationalError("DPY-4024: call timeout")
        return [{"SUBJECT_KIND": "tractor", "DOCUMENT_TYPE": "Страховка"}]


def _client(source: FakeDocuments, status: BridgeStatus) -> httpx.AsyncClient:
    app = FastAPI()
    app.include_router(build_router(source, status))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://bridge")


async def test_documents_follow_contract_and_failure_is_503() -> None:
    async with _client(FakeDocuments(), BridgeStatus(60)) as client:
        body = (await client.get("/documents", params={"tractor": "3"})).json()
        assert problems("tms-documents.schema.json", body) == []
        assert body["items"][0]["valid_until"] == "2027-01-31"
        assert (await client.get("/documents", params={"tractor": "3 OR 1=1"})).status_code == 422
    async with _client(FakeDocuments(is_down=True), BridgeStatus(60)) as client:
        assert (await client.get("/documents", params={"driver": "1"})).status_code == 503


async def test_document_types_follow_contract_and_failure_is_503() -> None:
    async with _client(FakeDocuments(), BridgeStatus(60)) as client:
        body = (await client.get("/document-types")).json()
        assert problems("tms-document-types.schema.json", body) == []
        assert body == {"items": [{"subject_kind": "tractor", "document_type": "Страховка"}]}
    async with _client(FakeDocuments(is_down=True), BridgeStatus(60)) as client:
        assert (await client.get("/document-types")).status_code == 503


async def test_readiness_by_role() -> None:
    status = BridgeStatus(60)
    async with _client(FakeDocuments(), status) as client:
        assert (await client.get("/health/ready")).status_code == 503
        status.role = Role.STANDBY
        assert (await client.get("/health/ready")).status_code == 200
        status.role = Role.LEADER
        assert (await client.get("/health/ready")).status_code == 503
        status.synced()
        assert (await client.get("/health/ready")).json()["role"] == "leader"


def test_settings_require_password_and_hide_it(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ORACLE_DSN", "RABBITMQ_URL", "DATABASE_URL"):
        monkeypatch.setenv(f"TMS_BRIDGE_{name}", "x")
    monkeypatch.delenv("TMS_BRIDGE_ORACLE_PASSWORD", raising=False)
    with pytest.raises(ConfigurationError):
        Settings.from_environment()
    monkeypatch.setenv("TMS_BRIDGE_ORACLE_PASSWORD", "secret-value")
    assert "secret-value" not in repr(Settings.from_environment())
