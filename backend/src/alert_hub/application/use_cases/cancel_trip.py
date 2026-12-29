"""trip.cancelled: рейс удалили в TMS или водитель отменил старт — контроль снимается (D-11)."""

from dataclasses import replace
from datetime import datetime

import structlog

from alert_hub.application.ports.tms import TripEventStore
from alert_hub.application.use_cases.close_trip_alerts import AlertClosing, close_trip_alerts
from alert_hub.application.use_cases.lock_trip_units import lock_trip_units
from alert_hub.application.use_cases.order_hygiene_alerts import OrderHygieneAlerts
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.binding.unit_periods import close_unit_periods
from alert_hub.domain.models.trip import TRIP_CANCELLED, Trip
from alert_hub.domain.models.trip_event import TripEvent

logger = structlog.get_logger(__name__)


class CancelTrip:
    """Отменяет рейс и закрывает его алерты. Более новый снимок открытого рейса вернёт контроль.

    Тревоги, которые сами не закрываются никогда (FR-3, FR-4), остаются людям: удалённый рейс их не отменяет.
    """

    def __init__(self, journal: RecordAlertEvent, hygiene: OrderHygieneAlerts) -> None:
        self._journal = journal
        self._hygiene = hygiene

    async def execute(self, store: TripEventStore, event: TripEvent) -> None:
        """Неизвестный рейс и событие старше сохранённого снимка пропускаются: порядок доставки не важен."""
        trip = await store.trips.find_by_tms_trip_id(event.tms_trip_id)
        if trip is None or event.cancelled_at is None or trip.snapshot_version >= event.snapshot_version:
            logger.info("trip_cancelled_ignored", known=trip is not None)
            return
        await lock_trip_units(store.units, trip, None)
        await store.trips.save_snapshot(_cancelled(trip, event.snapshot_version, event.cancelled_at))
        types = await store.alert_types.load_active()
        alerts = [
            alert
            for alert in await store.alerts.list_open_by_trip(trip.id)
            if (alert_type := types.get(alert.type_code)) is not None and alert_type.auto_resolvable
        ]
        details = (("reason", "trip_cancelled"),)
        closing = AlertClosing(AlertEvent.TRIP_CANCELLED, event.cancelled_at, details)
        await close_trip_alerts(self._journal, store, alerts, closing)
        # Просьба могла открыться ещё до рейса: в списке алертов рейса её нет.
        await self._hygiene.settle_left(store, (leg.tms_order_id for leg in trip.legs))


def _cancelled(trip: Trip, version: datetime, cancelled_at: datetime) -> Trip:
    periods = close_unit_periods(trip.unit_periods, cancelled_at)
    return replace(trip, status=TRIP_CANCELLED, snapshot_version=version, unit_periods=periods)
