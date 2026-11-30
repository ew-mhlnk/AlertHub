"""Связка сценариев приёма данных с портами и обработчики задач scheduled_jobs (этап 1)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta

from alert_hub.application.ports.cache import LastSeenCache
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.parameters import IngestionParametersSource
from alert_hub.application.ports.pft import PftClient
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.ports.telemetry import TelemetryParser
from alert_hub.application.use_cases.flush_last_seen import FlushLastSeen, FlushLastSeenDependencies
from alert_hub.application.use_cases.process_telemetry import ProcessTelemetry, ProcessTelemetryDependencies
from alert_hub.application.use_cases.reconcile_units_state import (
    UNITS_STATE_SCOPE,
    ReconcileDependencies,
    ReconcileUnitsState,
)
from alert_hub.application.use_cases.recover_gap import RecoverGap
from alert_hub.application.use_cases.run_due_jobs import JobHandler, handler_key
from alert_hub.application.use_cases.sync_units_registry import (
    UNITS_REGISTRY_SCOPE,
    SyncUnitsRegistry,
    SyncUnitsRegistryDependencies,
)
from alert_hub.config import IngestionSettings


@dataclass(frozen=True, slots=True)
class IngestionParts:
    """Реальные (или тестовые) реализации портов, из которых собираются сценарии."""

    unit_of_work: IngestionUnitOfWorkFactory
    parser: TelemetryParser
    parameters: IngestionParametersSource
    last_seen_cache: LastSeenCache
    clock: Clock
    pft: PftClient


def build_process_telemetry(parts: IngestionParts) -> ProcessTelemetry:
    """Сценарий приёма одного сообщения."""
    return ProcessTelemetry(
        ProcessTelemetryDependencies(
            unit_of_work=parts.unit_of_work,
            parser=parts.parser,
            parameters=parts.parameters,
            last_seen_cache=parts.last_seen_cache,
            clock=parts.clock,
        )
    )


def build_handlers(
    parts: IngestionParts, process_telemetry: ProcessTelemetry, settings: IngestionSettings
) -> Mapping[str, JobHandler]:
    """Обработчики задач: дозапрос пропусков, сверка seq, реестр трекеров, сброс LastSeen."""
    reconcile = ReconcileDependencies(parts.unit_of_work, parts.pft, parts.parameters, parts.clock)
    registry = SyncUnitsRegistryDependencies(parts.unit_of_work, parts.pft, parts.parameters, parts.clock)
    flush = FlushLastSeenDependencies(
        parts.unit_of_work, parts.last_seen_cache, parts.clock, timedelta(seconds=settings.last_seen_flush_interval_sec)
    )
    return {
        handler_key(JobKind.GAP_RECOVERY): RecoverGap(parts.pft, process_telemetry, settings.gap_page_size),
        handler_key(JobKind.RECONCILE, UNITS_STATE_SCOPE): ReconcileUnitsState(reconcile),
        handler_key(JobKind.RECONCILE, UNITS_REGISTRY_SCOPE): SyncUnitsRegistry(registry),
        handler_key(JobKind.LAST_SEEN_FLUSH): FlushLastSeen(flush),
    }
