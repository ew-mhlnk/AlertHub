"""Проверка документов водителя, тягача и прицепа (FR-5, FR-6, FR-20…FR-22; ТЗ 5.8; AGENTS 4, п. 9).

Один сценарий для всех поводов: POST /checks/trip, trip.opened, trip.closed и ежесуточная проверка.
TmsBridge вызывается вне транзакции (AGENTS 3, п. 10), результат пишется одной транзакцией. Источник
недоступен — TECH-DOCS и DocumentsUnavailableError наружу: API отвечает 503, задача повторится позже.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.documents import DocumentsPort, DocumentsQuery, DocumentsUnavailableError
from alert_hub.application.ports.documents_store import DocumentsParametersSource, DocumentsUnitOfWorkFactory
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, Resolving, TechnicalIssue
from alert_hub.application.use_cases.record_document_findings import (
    CheckTrigger,
    DocumentFindings,
    RecordDocumentFindings,
)
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.technical_types import TECH_DOCS
from alert_hub.domain.journal.timeline import SYSTEM_ACTOR, Actor
from alert_hub.domain.models.document import DocumentProblem
from alert_hub.domain.rules.document_check import check_date_for, checked_records, crew_key, find_document_problems

logger = structlog.get_logger(__name__)

SOURCE_RECOVERED = "documents_source_available"
MAX_REASON_LENGTH = 200


@dataclass(frozen=True, slots=True)
class DocumentCheckRequest:
    """Что проверить и почему. planned_start — плановое начало рейса из запроса TMS (может быть в будущем).

    planned_end — плановый конец открытого рейса: документы должны действовать до него (D-21).
    """

    query: DocumentsQuery
    trigger: CheckTrigger
    tms_trip_id: str | None = None
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    actor: Actor = SYSTEM_ACTOR


@dataclass(frozen=True, slots=True)
class DocumentCheckOutcome:
    """Ответ проверки: проблемы и алерт (FR-5, если есть, иначе FR-6; None — проблем нет)."""

    problems: tuple[DocumentProblem, ...]
    alert_id: UUID | None


@dataclass(frozen=True, slots=True)
class CheckTripDocumentsDependencies:
    """Порты и шаги проверки."""

    unit_of_work: DocumentsUnitOfWorkFactory
    documents: DocumentsPort
    parameters: DocumentsParametersSource
    clock: Clock
    technical: RaiseTechnicalAlert
    record: RecordDocumentFindings


class CheckTripDocuments:
    """Читает документы в TmsBridge, ищет просроченные и истекающие, пишет алерты или AuditLog."""

    def __init__(self, dependencies: CheckTripDocumentsDependencies) -> None:
        self._deps = dependencies

    async def execute(self, request: DocumentCheckRequest) -> DocumentCheckOutcome:
        """Недоступность источника — DocumentsUnavailableError после записи TECH-DOCS."""
        parameters = await self._deps.parameters.load()
        try:
            records = await self._deps.documents.find(request.query)
        except DocumentsUnavailableError as error:
            await self._report_unavailable(request, error)
            raise
        checked = checked_records(records, parameters.unchecked)
        now = self._deps.clock.now()
        check_date = check_date_for(now, parameters.zone, request.planned_start, request.planned_end)
        query = request.query
        findings = DocumentFindings(
            tms_trip_id=request.tms_trip_id,
            crew=crew_key(query.driver_tms_employee_id, query.tractor_id, query.trailer_id),
            trigger=request.trigger,
            check_date=check_date,
            problems=find_document_problems(checked, check_date, parameters.warn),
            actor=request.actor,
        )
        async with self._deps.unit_of_work() as unit_of_work:
            # Источник снова ответил: технический алерт о его недоступности больше не нужен.
            await self._deps.technical.resolve(unit_of_work, DedupValues(TECH_DOCS), Resolving(SOURCE_RECOVERED))
            alert_id = await self._deps.record.execute(unit_of_work, findings)
            await unit_of_work.commit()
        logger.info("trip_documents_checked", trigger=request.trigger.value, tms_trip_id=request.tms_trip_id,
                    documents=len(records), problems=len(findings.problems), alert_id=alert_id)  # fmt: skip
        return DocumentCheckOutcome(findings.problems, alert_id)

    async def _report_unavailable(self, request: DocumentCheckRequest, error: DocumentsUnavailableError) -> None:
        logger.error("documents_unavailable", trigger=request.trigger.value, tms_trip_id=request.tms_trip_id,
                     error=str(error))  # fmt: skip
        details = (("trigger", request.trigger.value), ("reason", str(error)[:MAX_REASON_LENGTH]))
        # Задачи по расписанию повторяются сами: каждую неудачную попытку в журнал не пишем, хватит одного алерта.
        issue = TechnicalIssue(DedupValues(TECH_DOCS), details, record_repeat=request.trigger is CheckTrigger.API)
        async with self._deps.unit_of_work() as unit_of_work:
            await self._deps.technical.execute(unit_of_work, issue)
            await unit_of_work.commit()
