"""Рейсы без трекера: привязка трекера, когда он нашёлся, и TECH-TRIP-UNIT, если нет (ТЗ 5.6, 5.7; AGENTS 4, пп. 4, 20).

Трекер ищется по прицепу в момент события рейса. Если его ещё нет (первая синхронизация реестра PFT
после старта не успела, новый прицеп в PFT появится только со следующей синхронизацией, сопоставление
не заведено), рейс сохраняется без трекера. Этот сценарий повторяет поиск сразу после синхронизации
реестра и по расписанию. Нашёлся — период открывается с начала рейса, и правила прогоняются по уже
сохранённым показаниям. Не нашёлся при проверке по расписанию — TECH-TRIP-UNIT: рейс без контроля виден.
"""

from datetime import datetime

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.parameters import IngestionParametersSource
from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.use_cases.lock_trip_units import lock_trip_units
from alert_hub.application.use_cases.raise_technical_alert import (
    TECH_TRIP_UNIT,
    RaiseTechnicalAlert,
    Resolving,
    TechnicalIssue,
)
from alert_hub.application.use_cases.reevaluate_trip import ReevaluateTrip
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.binding.unit_periods import attach_found_unit, is_waiting_for_unit
from alert_hub.domain.models.trip import Trip

logger = structlog.get_logger(__name__)

WAITING_TRIPS_SCOPE = "waiting_trips"
WAITING_TRIPS_BATCH = 500
"""Сколько рейсов без трекера разбирается за один проход; остальные — в следующий."""


class TripUnitAlerts:
    """TECH-TRIP-UNIT: открыть, пока у рейса нет трекера, и закрыть, когда трекер нашёлся."""

    def __init__(self, technical_alerts: RaiseTechnicalAlert) -> None:
        self._technical_alerts = technical_alerts

    async def raise_missing(self, store: TechnicalAlertStore, trip: Trip) -> None:
        """Открывает алерт; повторная проверка открытого алерта журнал не засоряет."""
        details = (("tms_trailer_id", trip.tms_trailer_id or ""), ("trailer_plate", trip.trailer_plate or ""))
        issue = TechnicalIssue(_values(trip), details, trip_id=trip.id, record_repeat=False)
        await self._technical_alerts.execute(store, issue)

    async def resolve(self, store: TechnicalAlertStore, trip: Trip) -> None:
        """Закрывает алерт рейса, если он был открыт."""
        await self._technical_alerts.resolve(store, _values(trip), Resolving("unit_bound"))


def _values(trip: Trip) -> DedupValues:
    return DedupValues(type_code=TECH_TRIP_UNIT, trip_id=trip.tms_trip_id)


class BindWaitingTrips:
    """Ищет трекеры для открытых рейсов, которые их ждут. Каждый рейс — своя транзакция."""

    def __init__(
        self, unit_of_work: IngestionUnitOfWorkFactory, reevaluate_trip: ReevaluateTrip, alerts: TripUnitAlerts
    ) -> None:
        self._unit_of_work = unit_of_work
        self._reevaluate_trip = reevaluate_trip
        self._alerts = alerts

    async def execute(self, raise_missing: bool) -> int:
        """Возвращает, скольким рейсам нашёлся трекер. raise_missing — открывать ли TECH-TRIP-UNIT."""
        async with self._unit_of_work() as unit_of_work:
            waiting = [trip.tms_trip_id for trip in await unit_of_work.trips.list_waiting_for_unit(WAITING_TRIPS_BATCH)]
        bound = 0
        for tms_trip_id in waiting:
            bound += await self._bind(tms_trip_id, raise_missing)
        if waiting:
            logger.info("waiting_trips_checked", waiting=len(waiting), bound=bound)
        return bound

    async def _bind(self, tms_trip_id: str, raise_missing: bool) -> int:
        async with self._unit_of_work() as unit_of_work:
            trip = await unit_of_work.trips.find_by_tms_trip_id(tms_trip_id)
            if trip is None or trip.tms_trailer_id is None:
                return 0
            unit_id = await unit_of_work.units.find_by_trailer(trip.tms_trailer_id, trip.trailer_plate)
            if unit_id is None:
                if raise_missing and is_waiting_for_unit(trip):
                    await self._alerts.raise_missing(unit_of_work, trip)
                    await unit_of_work.commit()
                return 0
            await lock_trip_units(unit_of_work.units, trip, unit_id)
            # Перечитываем под блокировкой: событие рейса могло успеть привязать трекер само.
            trip = await unit_of_work.trips.find_by_tms_trip_id(tms_trip_id)
            if trip is None or not is_waiting_for_unit(trip):
                return 0
            bound = attach_found_unit(trip, unit_id)
            await unit_of_work.trips.save_snapshot(bound)
            await self._alerts.resolve(unit_of_work, bound)
            await self._reevaluate_trip.execute(unit_of_work, bound)
            await unit_of_work.commit()
        logger.info("trip_unit_bound", tms_trip_id=tms_trip_id, unit_id=unit_id)
        return 1


class CheckWaitingTrips:
    """Проверка по расписанию (раз в units_state_interval): привязка и TECH-TRIP-UNIT для оставшихся."""

    periodic = True

    def __init__(self, bind: BindWaitingTrips, parameters: IngestionParametersSource, clock: Clock) -> None:
        self._bind = bind
        self._parameters = parameters
        self._clock = clock

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Возвращает следующий запуск."""
        await self._bind.execute(raise_missing=True)
        interval = (await self._parameters.load()).units_state_interval
        return next_waiting_trips_job(self._clock.now() + interval)


def next_waiting_trips_job(run_at: datetime) -> NewJob:
    """Следующая проверка рейсов без трекера. dedup_key — одна задача на кластер (NFR-4)."""
    return NewJob(
        kind=JobKind.RECONCILE,
        run_at=run_at,
        arguments={"scope": WAITING_TRIPS_SCOPE},
        dedup_key=f"reconcile:{WAITING_TRIPS_SCOPE}",
    )
