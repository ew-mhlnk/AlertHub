"""Документ водителя, тягача или прицепа и найденная по нему проблема (ТЗ 4.2, 5.8; FR-5, FR-6)."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class SubjectKind(StrEnum):
    """Чей документ: водителя (TDOKS, TSOTR), тягача (TDOKA) или прицепа (TDOKP)."""

    DRIVER = "driver"
    TRACTOR = "tractor"
    TRAILER = "trailer"


class ProblemKind(StrEnum):
    """Что не так с документом: просрочен (FR-5) или истекает в ближайшие дни (FR-6)."""

    EXPIRED = "expired"
    EXPIRING = "expiring"


@dataclass(frozen=True, slots=True, order=True)
class DocumentType:
    """Тип документа вместе с владельцем: «Авто-каско» тягача и прицепа включаются и выключаются отдельно."""

    subject_kind: SubjectKind
    name: str


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    """Действующий (не архивный) документ из TMS и его срок.

    warn_days — за сколько дней предупреждать: из TVADOK.DAYEND по типу документа. Для дат из TSOTR
    в TMS такого поля нет, поэтому None — тогда срок берётся из справочника Alert Hub (ТЗ 5.8).
    """

    subject_kind: SubjectKind
    subject_id: str
    document_type: str
    valid_until: date
    warn_days: int | None = None


@dataclass(frozen=True, slots=True)
class DocumentProblem:
    """Проблемный документ: сам документ и вид проблемы."""

    record: DocumentRecord
    kind: ProblemKind
