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
from alert_hub.domain.models.document import DocumentRecord, DocumentType, SubjectKind

SCHEMA_FILE = "tms-documents.schema.json"
TYPES_SCHEMA_FILE = "tms-document-types.schema.json"
DOCUMENTS_PATH = "/documents"
TYPES_PATH = "/document-types"


def load_documents_validator(contracts_dir: Path, schema_file: str = SCHEMA_FILE) -> Draft202012Validator:
    """Валидатор ответа по схеме из contracts/ (читается один раз при старте)."""
    schema = json.loads((contracts_dir / schema_file).read_text(encoding="utf-8"))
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
        document = await get_document(self._http, self._validator, DOCUMENTS_PATH, parameters)
        return tuple(_record(item) for item in document["items"])


class TmsBridgeDocumentTypes:
    """Реализация DocumentTypesPort: GET /document-types, validator — по tms-document-types.schema.json."""

    def __init__(self, http: httpx.AsyncClient, validator: Draft202012Validator) -> None:
        self._http = http
        self._validator = validator

    async def list_types(self) -> Sequence[DocumentType]:
        """Типы по владельцам и названию."""
        document = await get_document(self._http, self._validator, TYPES_PATH, {})
        types = {DocumentType(SubjectKind(item["subject_kind"]), item["document_type"]) for item in document["items"]}
        return sorted(types)


async def get_document(
    http: httpx.AsyncClient, validator: Draft202012Validator, path: str, parameters: dict[str, str]
) -> dict[str, Any]:
    """Ответ TmsBridge, проверенный по контракту. Любой сбой — DocumentsUnavailableError."""
    try:
        response = await http.get(path, params=parameters)
    except httpx.HTTPError as error:
        raise DocumentsUnavailableError(f"TmsBridge не ответил: {type(error).__name__}") from error
    if response.status_code != httpx.codes.OK:
        raise DocumentsUnavailableError(f"TmsBridge ответил {response.status_code}")
    try:
        document = response.json()
    except ValueError as error:
        raise DocumentsUnavailableError("TmsBridge вернул не JSON") from error
    problem = next(iter(validator.iter_errors(document)), None)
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
