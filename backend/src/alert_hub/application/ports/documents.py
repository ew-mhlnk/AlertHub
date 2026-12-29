"""Порт хранилища документов (ТЗ 5.8, FR-20…FR-22; AGENTS 4, п. 9).

Alert Hub не ходит в Oracle и не хранит копию документов: каждый раз спрашивает read-only эндпоинт TmsBridge.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from alert_hub.domain.models.document import DocumentRecord, DocumentType


@dataclass(frozen=True, slots=True)
class DocumentsQuery:
    """Чьи документы проверить: ID водителя (TSOTR.ID), тягача (KAVTO) и прицепа (KPRIC) в TMS.

    None — этого участника нет в рейсе (например, путевой лист без тягача): его документы не запрашиваются.
    """

    driver_tms_employee_id: str | None
    tractor_id: str | None
    trailer_id: str | None


class DocumentsUnavailableError(Exception):
    """Источник документов не ответил или ответил не по контракту: /checks/trip даёт 503, создаётся TECH-DOCS."""


class DocumentsPort(Protocol):
    """Чтение документов. В production — read-only эндпоинт TmsBridge с таймаутом 3 с (AGENTS 4, п. 9)."""

    async def find(self, query: DocumentsQuery) -> Sequence[DocumentRecord]:
        """Возвращает действующие (не архивные) документы. Недоступность — DocumentsUnavailableError."""
        ...


class DocumentTypesPort(Protocol):
    """Какие типы документов есть в TMS (D-23)."""

    async def list_types(self) -> Sequence[DocumentType]:
        """Типы по владельцам. Недоступность — DocumentsUnavailableError."""
        ...
