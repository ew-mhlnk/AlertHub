"""Событие trip.opened / updated / closed → рейс, задания, периоды трекера (ТЗ 5.7; AGENTS 4, пп. 4, 8, 20)."""

from dataclasses import dataclass

import structlog

from alert_hub.application.ports.rules_store import RulesParametersSource
from alert_hub.application.ports.tms import TripEventStore
from alert_hub.application.use_cases.bind_waiting_trips import TripUnitAlerts
from alert_hub.application.use_cases.documents_jobs import documents_check_job
from alert_hub.application.use_cases.lock_trip_units import lock_trip_units
from alert_hub.application.use_cases.record_document_findings import CheckTrigger
from alert_hub.application.use_cases.reevaluate_trip import ReevaluateTrip
from alert_hub.application.use_cases.sync_trip_employees import SyncTripEmployees
from alert_hub.application.use_cases.trip_temperature_alerts import TripTemperatureAlerts
from alert_hub.domain.binding.trip_snapshot import (
    SnapshotMissingError,
    TripSnapshotInput,
    build_trip,
    rules_inputs_changed,
)
from alert_hub.domain.models.trip import Trip
from alert_hub.domain.models.trip_event import TripEvent, TripEventKind

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TripSnapshotAlerts:
    """Технические алерты о качестве данных рейса: нет трекера (TECH-TRIP-UNIT), нет температуры (TECH-TRIP-TEMP)."""

    unit: TripUnitAlerts
    temperature: TripTemperatureAlerts


class ApplyTripSnapshot:
    """Сохраняет снимок рейса и при необходимости заново прогоняет правила по его показаниям."""

    def __init__(
        self, parameters: RulesParametersSource, reevaluate_trip: ReevaluateTrip, alerts: TripSnapshotAlerts,
        sync_employees: SyncTripEmployees,
    ) -> None:  # fmt: skip
        self._parameters = parameters
        self._reevaluate_trip = reevaluate_trip
        self._alerts = alerts
        self._sync_employees = sync_employees

    async def execute(self, store: TripEventStore, event: TripEvent) -> None:
        """Событие старше сохранённого снимка игнорируется: порядок доставки не важен (AGENTS 4, п. 13)."""
        snapshot = event.snapshot
        if snapshot is None:
            raise SnapshotMissingError(f"Событие {event.kind} без снимка")
        existing = await store.trips.find_by_tms_trip_id(event.tms_trip_id)
        if existing is not None and existing.snapshot_version >= event.snapshot_version:
            logger.info("trip_event_outdated", snapshot_version=event.snapshot_version.isoformat(),
                        stored_version=existing.snapshot_version.isoformat())  # fmt: skip
            return
        unit_id = await store.units.find_by_trailer(snapshot.tms_trailer_id, snapshot.trailer_plate)
        if unit_id is None:
            # Не ошибка: трекер найдёт BindWaitingTrips после синхронизации реестра или по расписанию.
            logger.warning("trip_trailer_without_unit", tms_trailer_id=snapshot.tms_trailer_id)
        await lock_trip_units(store.units, existing, unit_id)
        mode_codes = (await self._parameters.load()).reefer_mode_codes
        trip = build_trip(TripSnapshotInput(event, existing, unit_id, mode_codes))
        await store.trips.save_snapshot(trip)
        logger.info("trip_snapshot_saved", trip_event=event.kind.value, status=trip.status, unit_id=unit_id)
        await _schedule_documents_check(store, event)
        # Ответственные — до прогона правил: алерты, созданные прогоном, сразу назначаются водителю (FR-30).
        await self._sync_employees.execute(store, trip, snapshot.employees)
        # После ответственных: просьбу выставить температуру получает менеджер этого рейса (D-9).
        await self._alerts.temperature.check(store, trip)
        if unit_id is not None:
            await self._alerts.unit.resolve(store, trip)
        if _needs_rerun(existing, trip, event):
            await self._reevaluate_trip.execute(store, trip)


async def _schedule_documents_check(store: TripEventStore, event: TripEvent) -> None:
    # Документы проверяются при открытии и закрытии рейса (ТЗ 5.8; FR-22). TmsBridge здесь не вызываем:
    # задача в той же транзакции, что и снимок, а сама проверка — вне её (AGENTS 3, п. 10).
    trigger = _DOCUMENT_TRIGGERS.get(event.kind)
    if trigger is not None:
        await store.jobs.schedule(documents_check_job(event.tms_trip_id, trigger, event.occurred_at))


_DOCUMENT_TRIGGERS = {TripEventKind.OPENED: CheckTrigger.TRIP_OPENED, TripEventKind.CLOSED: CheckTrigger.TRIP_CLOSED}


def _needs_rerun(existing: Trip | None, trip: Trip, event: TripEvent) -> bool:
    if existing is None or event.kind is TripEventKind.OPENED:
        return True
    return rules_inputs_changed(existing, trip)
