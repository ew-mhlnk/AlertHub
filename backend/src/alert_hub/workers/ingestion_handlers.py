"""Связка сценариев приёма данных с портами и обработчики задач scheduled_jobs (этапы 1 и 2)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta

from alert_hub.application.ports.cache import LastSeenCache
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.parameters import IngestionParametersSource
from alert_hub.application.ports.pft import PftClient
from alert_hub.application.ports.rules_store import RulesParametersSource
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.ports.telemetry import TelemetryParser
from alert_hub.application.ports.tms import TripEventParser
from alert_hub.application.use_cases.bind_waiting_trips import WAITING_TRIPS_SCOPE, CheckWaitingTrips
from alert_hub.application.use_cases.flush_last_seen import FlushLastSeen, FlushLastSeenDependencies
from alert_hub.application.use_cases.process_telemetry import ProcessTelemetry, ProcessTelemetryDependencies
from alert_hub.application.use_cases.process_trip_event import ProcessTripEvent, ProcessTripEventDependencies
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
from alert_hub.workers.rules_wiring import RulesServices


@dataclass(frozen=True, slots=True)
class IngestionParts:
    """Реальные (или тестовые) реализации портов, из которых собираются сценарии."""

    unit_of_work: IngestionUnitOfWorkFactory
    parser: TelemetryParser
    parameters: IngestionParametersSource
    last_seen_cache: LastSeenCache
    clock: Clock
    pft: PftClient
    rules_parameters: RulesParametersSource
    trip_event_parser: TripEventParser


def build_process_telemetry(parts: IngestionParts, services: RulesServices) -> ProcessTelemetry:
    """Сценарий приёма одного сообщения трекера: seq, показания, правила, LastSeen."""
    return ProcessTelemetry(
        ProcessTelemetryDependencies(
            unit_of_work=parts.unit_of_work,
            parser=parts.parser,
            parameters=parts.parameters,
            last_seen_cache=parts.last_seen_cache,
            clock=parts.clock,
            rules=services.run_rules,
            reject=services.reject,
            invalid_clock=services.invalid_clock,
        )
    )


def build_process_trip_event(parts: IngestionParts, services: RulesServices) -> ProcessTripEvent:
    """Сценарий приёма события TmsBridge."""
    return ProcessTripEvent(
        ProcessTripEventDependencies(
            unit_of_work=parts.unit_of_work,
            parser=parts.trip_event_parser,
            apply_snapshot=services.apply_snapshot,
            cancel_order=services.cancel_order,
            cancel_trip=services.cancel_trip,
            apply_order=services.apply_order,
            apply_employee=services.apply_employee,
            reject=services.reject,
        )
    )


def build_handlers(
    parts: IngestionParts, process_telemetry: ProcessTelemetry, services: RulesServices, settings: IngestionSettings
) -> Mapping[str, JobHandler]:
    """Обработчики задач: дозапрос пропусков, сверка seq, реестр трекеров, сброс LastSeen, рейсы без трекера."""
    reconcile = ReconcileDependencies(parts.unit_of_work, parts.pft, parts.parameters, parts.clock)
    registry = SyncUnitsRegistryDependencies(
        parts.unit_of_work, parts.pft, parts.parameters, parts.clock, services.waiting_trips
    )
    flush = FlushLastSeenDependencies(
        parts.unit_of_work, parts.last_seen_cache, parts.clock, timedelta(seconds=settings.last_seen_flush_interval_sec)
    )
    return {
        handler_key(JobKind.GAP_RECOVERY): RecoverGap(
            parts.pft, process_telemetry, settings.gap_page_size, services.report_gap
        ),
        handler_key(JobKind.RECONCILE, UNITS_STATE_SCOPE): ReconcileUnitsState(reconcile),
        handler_key(JobKind.RECONCILE, UNITS_REGISTRY_SCOPE): SyncUnitsRegistry(registry),
        handler_key(JobKind.LAST_SEEN_FLUSH): FlushLastSeen(flush),
        handler_key(JobKind.RECONCILE, WAITING_TRIPS_SCOPE): CheckWaitingTrips(
            services.waiting_trips, parts.parameters, parts.clock
        ),
    }
