"""Сборка проверки документов из портов: ей пользуются и API (POST /checks/trip), и воркер (задачи по рейсам).

FR-5, FR-6, FR-20…FR-22; AGENTS 4, п. 9. Новые алерты получают получателей и задачи отправки так же, как
алерты правил (OpenAlert, этап 3), и эскалируются по обычным таймерам SLA (этап 4).
"""

from dataclasses import dataclass

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.documents import DocumentsPort
from alert_hub.application.ports.documents_store import DocumentsParametersSource, DocumentsUnitOfWorkFactory
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.check_trip_documents import CheckTripDocuments, CheckTripDocumentsDependencies
from alert_hub.application.use_cases.documents_jobs import RunTripDocumentsCheck, ScheduleDailyDocumentsChecks
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.record_document_findings import RecordDocumentFindings


@dataclass(frozen=True, slots=True)
class DocumentsParts:
    """Порты проверки документов."""

    unit_of_work: DocumentsUnitOfWorkFactory
    documents: DocumentsPort
    parameters: DocumentsParametersSource
    clock: Clock


@dataclass(frozen=True, slots=True)
class DocumentsServices:
    """Синхронная проверка и обработчики задач documents_check / documents_daily_check."""

    check: CheckTripDocuments
    trip_check: RunTripDocumentsCheck
    daily: ScheduleDailyDocumentsChecks


def build_documents_services(parts: DocumentsParts) -> DocumentsServices:
    """Связывает сценарии. Журнал и открытие алертов — те же, что у правил и технических алертов."""
    journal = RecordAlertEvent(parts.clock)
    opener = OpenAlert(parts.clock, AssignRecipients(parts.clock), journal)
    check = CheckTripDocuments(
        CheckTripDocumentsDependencies(
            unit_of_work=parts.unit_of_work,
            documents=parts.documents,
            parameters=parts.parameters,
            clock=parts.clock,
            technical=RaiseTechnicalAlert(opener, journal, parts.clock),
            record=RecordDocumentFindings(opener, journal, parts.clock),
        )
    )
    return DocumentsServices(
        check=check,
        trip_check=RunTripDocumentsCheck(parts.unit_of_work, check),
        daily=ScheduleDailyDocumentsChecks(parts.unit_of_work, parts.parameters, parts.clock),
    )
