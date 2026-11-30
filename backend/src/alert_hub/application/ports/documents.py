"""Порт хранилища документов (ТЗ 5.8, FR-20…FR-22; AGENTS 4, п. 9)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True, slots=True)
class DocumentsQuery:
    """Чьи документы проверить: ID водителя, тягача и прицепа в TMS."""

    driver_tms_employee_id: str
    tractor_id: str
    trailer_id: str


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    """Документ и его срок. warn_days — за сколько дней предупреждать (TVADOK.DAYEND или справочник, FR-6)."""

    subject_kind: str
    subject_id: str
    document_type: str
    valid_until: date
    warn_days: int


class DocumentsUnavailableError(Exception):
    """Источник документов не ответил: /checks/trip отвечает 503, создаётся TECH-DOCS (AGENTS 4, п. 9)."""


class DocumentsPort(Protocol):
    """Чтение документов. В production — read-only эндпоинт TmsBridge с таймаутом 3 с."""

    async def find(self, query: DocumentsQuery) -> Sequence[DocumentRecord]:
        """Возвращает действующие (не архивные) документы. Недоступность — DocumentsUnavailableError."""
        ...
