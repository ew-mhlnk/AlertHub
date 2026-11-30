"""Записать результат проверки документов: алерты FR-5 и FR-6 или запись в AuditLog (FR-21, FR-22; AGENTS 4, п. 9).

Один открытый алерт FR-5 и один FR-6 на рейс (ключ {type_code}:trip:{tms_trip_id}, AGENTS 4, п. 1); список
проблемных документов — в журнале алерта. Повторная проверка с тем же списком по расписанию журнал не засоряет,
а закрытый вручную алерт заново не открывает: новый алерт — только если набор документов изменился.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from uuid import UUID

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.documents_store import DocumentsStore
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.dedup import DedupValues, render_dedup_key
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert
from alert_hub.domain.journal.timeline import Actor
from alert_hub.domain.models.alert import Alert, CriteriaSnapshot
from alert_hub.domain.models.document import DocumentProblem, ProblemKind
from alert_hub.domain.rules.document_check import PROBLEM_TYPE_CODES, describe_problems, problems_of_kind

logger = structlog.get_logger(__name__)

ACTION_DOCUMENTS_CHECKED = "documents.checked"


class CheckTrigger(StrEnum):
    """Откуда пришла проверка (ТЗ 5.8): синхронный вызов TMS, события рейса или ежесуточная проверка."""

    API = "checks_trip"
    TRIP_OPENED = "trip.opened"
    TRIP_CLOSED = "trip.closed"
    DAILY = "daily"


@dataclass(frozen=True, slots=True)
class DocumentFindings:
    """Итог одной проверки. crew — «водитель/тягач/прицеп»: ключ алерта, если номера рейса ещё нет."""

    tms_trip_id: str | None
    crew: str
    trigger: CheckTrigger
    check_date: date
    problems: tuple[DocumentProblem, ...]
    actor: Actor


class RecordDocumentFindings:
    """Открывает или дополняет алерты по видам проблем. Возвращает алерт для ответа API (FR-5 важнее FR-6)."""

    def __init__(self, opener: OpenAlert, journal: RecordAlertEvent, clock: Clock) -> None:
        self._opener = opener
        self._journal = journal
        self._clock = clock

    async def execute(self, store: DocumentsStore, findings: DocumentFindings) -> UUID | None:
        """Без проблем — запись в AuditLog и None."""
        if not findings.problems:
            await self._audit_clean(store, findings)
            return None
        alert_ids: dict[ProblemKind, UUID] = {}
        for kind in (ProblemKind.EXPIRED, ProblemKind.EXPIRING):
            selected = problems_of_kind(findings.problems, kind)
            if not selected:
                continue
            alert_id = await self._record_kind(store, findings, kind, selected)
            if alert_id is not None:
                alert_ids[kind] = alert_id
        return alert_ids.get(ProblemKind.EXPIRED) or alert_ids.get(ProblemKind.EXPIRING)

    async def _record_kind(
        self, store: DocumentsStore, findings: DocumentFindings, kind: ProblemKind,
        problems: tuple[DocumentProblem, ...],
    ) -> UUID | None:  # fmt: skip
        type_code = PROBLEM_TYPE_CODES[kind]
        alert_type = (await store.alert_types.load_active()).get(type_code)
        if alert_type is None:
            logger.warning("document_alert_type_inactive", type_code=type_code)
            return None
        values = DedupValues(type_code, trip_id=findings.tms_trip_id, crew=findings.crew)
        dedup_key = render_dedup_key(alert_type.dedup_template, values)
        documents = describe_problems(problems)
        details = _details(findings, documents)
        open_alert = await store.alerts.find_open_by_dedup_key(dedup_key)
        if open_alert is not None:
            await self._repeat(store, findings, open_alert, details)
            return open_alert.id
        if await self._already_closed_for_same(store, findings, dedup_key, documents):
            return None
        trip = None if findings.tms_trip_id is None else await store.trips.find_by_tms_trip_id(findings.tms_trip_id)
        new_alert = NewAlert(
            alert_type=alert_type,
            dedup_key=dedup_key,
            triggered_at=self._clock.now(),
            directory_revision=await store.alert_types.revision(),
            trip_id=None if trip is None else trip.id,
            criteria_snapshot=CriteriaSnapshot(tms_trip_id=findings.tms_trip_id),
        )
        alert = await self._opener.execute(store, new_alert, details)
        return alert.id

    async def _repeat(
        self, store: DocumentsStore, findings: DocumentFindings, alert: Alert, details: tuple[tuple[str, str], ...]
    ) -> None:
        # Ежесуточная проверка с тем же списком ничего нового не говорит: в журнал не пишем (FR-14 без шума).
        if findings.trigger is CheckTrigger.DAILY:
            documents = dict(details)["documents"]
            if await store.document_checks.latest_documents(alert.id) == documents:
                return
        change = AlertChange(alert, AlertEvent.VIOLATION_REPEATED, self._clock.now(), details, findings.actor)
        await self._journal.execute(store, change)

    async def _already_closed_for_same(
        self, store: DocumentsStore, findings: DocumentFindings, dedup_key: str, documents: str
    ) -> bool:
        # Закрытый вручную алерт по тем же документам ежесуточная проверка заново не открывает: люди уже
        # разобрались. Проверка при открытии или закрытии рейса и вызов TMS открывают новый (ТЗ 4.2, FR-21).
        if findings.trigger is not CheckTrigger.DAILY:
            return False
        latest = await store.alerts.find_latest_by_dedup_key(dedup_key)
        if latest is None:
            return False
        return await store.document_checks.latest_documents(latest.id) == documents

    async def _audit_clean(self, store: DocumentsStore, findings: DocumentFindings) -> None:
        target_type, target_id = ("trip", findings.tms_trip_id) if findings.tms_trip_id else ("crew", findings.crew)
        record = AuditRecord(
            actor=findings.actor,
            action=ACTION_DOCUMENTS_CHECKED,
            target_type=target_type,
            target_id=target_id,
            details=_details(findings, ""),
        )
        await store.audit.append(record)


def _details(findings: DocumentFindings, documents: str) -> tuple[tuple[str, str], ...]:
    return (
        ("trigger", findings.trigger.value),
        ("check_date", findings.check_date.isoformat()),
        ("crew", findings.crew),
        ("documents", documents),
    )
