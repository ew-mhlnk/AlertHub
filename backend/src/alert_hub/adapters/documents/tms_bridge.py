"""DocumentsPort через read-only эндпоинт TmsBridge GET /documents (ТЗ 5.8; AGENTS 4, п. 9; 9.3).

Alert Hub не ходит в Oracle и не хранит копию документов. Таймаут 3 с: проверка перед рейсом синхронная,
и TMS ждёт ответа. Любой сбой (сеть, таймаут, не 200, ответ не по контракту) — DocumentsUnavailableError.
"""

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from jsonschema import Draft202012Validator, FormatChecker

from alert_hub.application.ports.documents import DocumentsQuery, DocumentsUnavailableError
from alert_hub.domain.models.document import DocumentRecord, SubjectKind

SCHEMA_FILE = "tms-documents.schema.json"
DOCUMENTS_PATH = "/documents"


def load_documents_validator(contracts_dir: Path) -> Draft202012Validator:
    """Валидатор ответа по contracts/tms-documents.schema.json (читается один раз при старте)."""
    schema = json.loads((contracts_dir / SCHEMA_FILE).read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


class TmsBridgeDocuments:
    """Реализация DocumentsPort на httpx. Клиент создаётся с base_url TmsBridge и явными таймаутами."""

    def __init__(self, http: httpx.AsyncClient, validator: Draft202012Validator) -> None:
        self._http = http
        self._validator = validator

    async def find(self, query: DocumentsQuery) -> Sequence[DocumentRecord]:
        """Документы водителя, тягача и прицепа. Пустой запрос (никого нет) — пустой список без вызова."""
        parameters = _parameters(query)
        if not parameters:
            return ()
        document = await self._get(parameters)
        return tuple(_record(item) for item in document["items"])

    async def _get(self, parameters: dict[str, str]) -> dict[str, Any]:
        try:
            response = await self._http.get(DOCUMENTS_PATH, params=parameters)
        except httpx.HTTPError as error:
            raise DocumentsUnavailableError(f"TmsBridge не ответил: {type(error).__name__}") from error
        if response.status_code != httpx.codes.OK:
            raise DocumentsUnavailableError(f"TmsBridge ответил {response.status_code}")
        try:
            document = response.json()
        except ValueError as error:
            raise DocumentsUnavailableError("TmsBridge вернул не JSON") from error
        problem = next(iter(self._validator.iter_errors(document)), None)
        if problem is not None:
            raise DocumentsUnavailableError(f"Ответ TmsBridge не по контракту: {problem.message}")
        return dict(document)


def _parameters(query: DocumentsQuery) -> dict[str, str]:
    # Участника без номера не передаём: TmsBridge вернёт документы только тех, кто есть в рейсе.
    candidates = {"driver": query.driver_tms_employee_id, "tractor": query.tractor_id, "trailer": query.trailer_id}
    return {name: value for name, value in candidates.items() if value}


def _record(item: dict[str, Any]) -> DocumentRecord:
    return DocumentRecord(
        subject_kind=SubjectKind(item["subject_kind"]),
        subject_id=item["subject_id"],
        document_type=item["document_type"],
        valid_until=date.fromisoformat(item["valid_until"]),
        warn_days=item["warn_days"],
    )


def build_documents_client(base_url: str, timeout_sec: float) -> httpx.AsyncClient:
    """Клиент TmsBridge с явными таймаутами и ограниченным пулом соединений (AGENTS 9.3)."""
    return httpx.AsyncClient(
        base_url=base_url,
        timeout=httpx.Timeout(timeout_sec, connect=min(timeout_sec, 3.0)),
        limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
    )
