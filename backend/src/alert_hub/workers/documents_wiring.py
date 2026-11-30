"""Сборка проверки документов для воркера (этап 6): TmsBridge, параметры и обработчики задач.

FR-5, FR-6, FR-22; ТЗ 5.8. Проверки после trip.opened / trip.closed и ежесуточный обход идут через scheduled_jobs.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.db.documents_parameters import SqlDocumentsParameters
from alert_hub.adapters.documents.tms_bridge import TmsBridgeDocuments, build_documents_client, load_documents_validator
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.documents_store import DocumentsUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.use_cases.documents_assembly import DocumentsParts, build_documents_services
from alert_hub.application.use_cases.run_due_jobs import JobHandler, handler_key
from alert_hub.config import DocumentsSettings


@dataclass(frozen=True, slots=True)
class DocumentsWorkerParts:
    """Обработчики задач проверки документов и закрытие HTTP-клиента TmsBridge при остановке."""

    handlers: dict[str, JobHandler]
    close: Callable[[], Awaitable[None]]
    ensure_daily: Callable[[], Awaitable[None]]


def build_documents_handlers(
    engine: AsyncEngine, unit_of_work: DocumentsUnitOfWorkFactory, settings: DocumentsSettings, clock: Clock
) -> DocumentsWorkerParts:
    """documents_check и documents_daily_check. Параметры справочника перечитываются без кэша дольше 30 с."""
    http = build_documents_client(settings.tms_bridge_url, settings.timeout_sec)
    services = build_documents_services(
        DocumentsParts(
            unit_of_work=unit_of_work,
            documents=TmsBridgeDocuments(http, load_documents_validator(settings.contracts_dir)),
            parameters=SqlDocumentsParameters(engine, settings.parameters_cache_ttl_sec),
            clock=clock,
        )
    )
    handlers: dict[str, JobHandler] = {
        handler_key(JobKind.DOCUMENTS_CHECK): services.trip_check,
        handler_key(JobKind.DOCUMENTS_DAILY_CHECK): services.daily,
    }
    return DocumentsWorkerParts(handlers, http.aclose, services.daily.ensure_scheduled)
