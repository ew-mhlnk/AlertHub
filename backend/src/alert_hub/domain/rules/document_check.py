"""Проверка документов рейса: дата проверки, срок предупреждения и список проблем (FR-5, FR-6; ТЗ 5.8).

Чистые функции без ввода-вывода: документы приносит адаптер TmsBridge, алерты открывает сценарий.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, tzinfo

from alert_hub.domain.models.document import DocumentProblem, DocumentRecord, DocumentType, ProblemKind, SubjectKind
from alert_hub.domain.rules.fr05_document_expired import DOCUMENT_EXPIRED_CODE, is_document_expired
from alert_hub.domain.rules.fr06_document_expiring import DOCUMENT_EXPIRING_CODE, is_document_expiring

PROBLEM_TYPE_CODES: Mapping[ProblemKind, str] = {
    ProblemKind.EXPIRED: DOCUMENT_EXPIRED_CODE,
    ProblemKind.EXPIRING: DOCUMENT_EXPIRING_CODE,
}
"""Вид проблемы → тип алерта: просроченные документы дают FR-5, истекающие — FR-6."""


@dataclass(frozen=True, slots=True)
class WarnDaysPolicy:
    """За сколько дней предупреждать, если TMS этого не прислала (даты из TSOTR, ТЗ 5.8; FR-11).

    by_type — по типу документа (MED, VIEZD, ...); default_days — для остальных типов.
    """

    default_days: int
    by_type: Mapping[str, int] = field(default_factory=dict)

    def warn_days_for(self, record: DocumentRecord) -> int:
        """Срок из TMS (TVADOK.DAYEND) важнее справочника Alert Hub."""
        if record.warn_days is not None:
            return record.warn_days
        return self.by_type.get(record.document_type, self.default_days)


def check_date_for(
    now: datetime, zone: tzinfo, planned_start: datetime | None = None, planned_end: datetime | None = None
) -> date:
    """На какую дату проверять документы.

    Даты в TMS — местные, поэтому «сегодня» берётся в часовом поясе справочника, а не в UTC (NFR-6: UTC
    в хранении, местное время — только для дат документов и текста). Проверка перед рейсом с будущим
    плановым началом смотрит на день начала: документ должен действовать, когда рейс начнётся. У открытого
    рейса смотрим на плановый конец: документ не должен кончиться в пути (D-21).
    """
    today = now.astimezone(zone).date()
    planned = [moment.astimezone(zone).date() for moment in (planned_start, planned_end) if moment is not None]
    return max([today, *planned])


def checked_records(records: Sequence[DocumentRecord], unchecked: Collection[DocumentType]) -> list[DocumentRecord]:
    """Документы без типов, выключенных в консоли (D-23). Новый тип из TMS проверяется, пока его не выключат."""
    return [record for record in records if DocumentType(record.subject_kind, record.document_type) not in unchecked]


def find_document_problems(
    records: Sequence[DocumentRecord], check_date: date, policy: WarnDaysPolicy
) -> tuple[DocumentProblem, ...]:
    """Проблемные документы в устойчивом порядке (чей, чей номер, тип, срок): так сравниваются проверки."""
    problems: list[DocumentProblem] = []
    for record in _latest(records):
        if is_document_expired(record, check_date):
            problems.append(DocumentProblem(record, ProblemKind.EXPIRED))
        elif is_document_expiring(record, check_date, policy.warn_days_for(record)):
            problems.append(DocumentProblem(record, ProblemKind.EXPIRING))
    return tuple(sorted(problems, key=_order))


def _latest(records: Sequence[DocumentRecord]) -> list[DocumentRecord]:
    # Документ продлили, а старый в архив не убрали: решает самый поздний срок того же типа у того же владельца (D-21).
    latest: dict[tuple[SubjectKind, str, str], DocumentRecord] = {}
    for record in records:
        key = (record.subject_kind, record.subject_id, record.document_type)
        known = latest.get(key)
        if known is None or record.valid_until > known.valid_until:
            latest[key] = record
    return list(latest.values())


def problems_of_kind(problems: Sequence[DocumentProblem], kind: ProblemKind) -> tuple[DocumentProblem, ...]:
    """Проблемы одного вида: каждая идёт в свой алерт (FR-5 или FR-6)."""
    return tuple(problem for problem in problems if problem.kind is kind)


def describe_problems(problems: Sequence[DocumentProblem]) -> str:
    """Список проблем одной строкой для журнала алерта, например «trailer 7 INSURANCE до 2026-11-29».

    По этой же строке видно, изменился ли набор проблемных документов с прошлой проверки. Здесь только
    номера из TMS, без ФИО и контактов (AGENTS 4, п. 23).
    """
    return "; ".join(_describe(problem.record) for problem in problems)


def crew_key(driver_id: str | None, tractor_id: str | None, trailer_id: str | None) -> str:
    """Ключ проверки без номера рейса: водитель/тягач/прицеп (ключ дедупликации, AGENTS 4, п. 1)."""
    return "/".join(part or "-" for part in (driver_id, tractor_id, trailer_id))


def _describe(record: DocumentRecord) -> str:
    return f"{record.subject_kind.value} {record.subject_id} {record.document_type} до {record.valid_until.isoformat()}"


def _order(problem: DocumentProblem) -> tuple[str, str, str, date]:
    record = problem.record
    return (record.subject_kind.value, record.subject_id, record.document_type, record.valid_until)


def next_daily_run(now: datetime, zone: tzinfo, hour: int) -> datetime:
    """Ближайший момент «hour:00 по местному времени» строго после now, в UTC (NFR-6).

    Ежесуточная проверка идёт утром по местному времени, до выезда рейсов (ТЗ 5.8).
    """
    local_now = now.astimezone(zone)
    candidate = local_now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate <= local_now:
        candidate += timedelta(days=1)
    return candidate.astimezone(UTC)
