"""Адаптер документов TmsBridge (ТЗ 5.8; AGENTS 4, п. 9; 9.3): ответ по контракту и любой сбой как недоступность.

HTTP подменяется httpx.MockTransport: проверяется ровно то, что адаптер делает с ответом.
"""

from collections.abc import Callable
from datetime import date

import httpx
import pytest

from alert_hub.adapters.documents.tms_bridge import (
    TYPES_SCHEMA_FILE,
    TmsBridgeDocuments,
    TmsBridgeDocumentTypes,
    load_documents_validator,
)
from alert_hub.application.ports.documents import DocumentsQuery, DocumentsUnavailableError
from alert_hub.domain.models.document import DocumentRecord, DocumentType, SubjectKind
from helpers.contracts import CONTRACTS_DIR

QUERY = DocumentsQuery("1042", "3001", "4001")
VALIDATOR = load_documents_validator(CONTRACTS_DIR)
TRAILER_INSURANCE = {
    "subject_kind": "trailer",
    "subject_id": "4001",
    "document_type": "INSURANCE",
    "valid_until": "2026-11-29",
    "warn_days": 10,
}


def _adapter(handler: Callable[[httpx.Request], httpx.Response]) -> tuple[TmsBridgeDocuments, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    http = httpx.AsyncClient(base_url="http://bridge.test", transport=httpx.MockTransport(record))
    return TmsBridgeDocuments(http, VALIDATOR), seen


async def test_documents_are_parsed_and_query_passes_participants() -> None:
    driver_med = {**TRAILER_INSURANCE, "subject_kind": "driver", "subject_id": "1042", "document_type": "MED",
                  "warn_days": None}  # fmt: skip
    adapter, seen = _adapter(lambda _request: httpx.Response(200, json={"items": [TRAILER_INSURANCE, driver_med]}))
    records = await adapter.find(QUERY)
    assert records == (
        DocumentRecord(SubjectKind.TRAILER, "4001", "INSURANCE", date(2026, 11, 29), 10),
        DocumentRecord(SubjectKind.DRIVER, "1042", "MED", date(2026, 11, 29), None),
    )
    assert dict(seen[0].url.params) == {"driver": "1042", "tractor": "3001", "trailer": "4001"}


async def test_missing_participant_is_not_sent_and_empty_query_makes_no_call() -> None:
    adapter, seen = _adapter(lambda _request: httpx.Response(200, json={"items": []}))
    await adapter.find(DocumentsQuery("1042", None, "4001"))
    assert dict(seen[0].url.params) == {"driver": "1042", "trailer": "4001"}
    assert await adapter.find(DocumentsQuery(None, None, None)) == ()
    assert len(seen) == 1


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("слишком долго", request=request)


@pytest.mark.parametrize(
    "handler",
    [
        _timeout,
        lambda _request: httpx.Response(500, json={"detail": "oracle down"}),
        lambda _request: httpx.Response(200, text="not json"),
        lambda _request: httpx.Response(200, json={"documents": []}),  # нет items
        lambda _request: httpx.Response(200, json={"items": [{**TRAILER_INSURANCE, "valid_until": "29.11.2026"}]}),
        lambda _request: httpx.Response(200, json={"items": [{**TRAILER_INSURANCE, "subject_kind": "cargo"}]}),
    ],
    ids=["timeout", "http-500", "not-json", "no-items", "bad-date", "unknown-subject"],
)
async def test_any_failure_is_documents_unavailable(handler: Callable[[httpx.Request], httpx.Response]) -> None:
    adapter, _seen = _adapter(handler)
    with pytest.raises(DocumentsUnavailableError):
        await adapter.find(QUERY)


async def test_document_types_are_read_and_failure_is_unavailable() -> None:
    def types(handler: Callable[[httpx.Request], httpx.Response]) -> TmsBridgeDocumentTypes:
        http = httpx.AsyncClient(base_url="http://bridge.test", transport=httpx.MockTransport(handler))
        return TmsBridgeDocumentTypes(http, load_documents_validator(CONTRACTS_DIR, TYPES_SCHEMA_FILE))

    items = [{"subject_kind": "trailer", "document_type": "Авто-каско"}]
    found = await types(lambda _request: httpx.Response(200, json={"items": items})).list_types()
    assert found == [DocumentType(SubjectKind.TRAILER, "Авто-каско")]
    with pytest.raises(DocumentsUnavailableError):
        await types(lambda _request: httpx.Response(404, json={})).list_types()
