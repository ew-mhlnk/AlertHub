"""order.cancelled: отмена задания заказа и авто-закрытие его алертов с записью в журнал (AGENTS 4, п. 8)."""

import structlog

from alert_hub.application.ports.tms import TripEventStore
from alert_hub.application.use_cases.close_trip_alerts import AlertClosing, close_trip_alerts
from alert_hub.application.use_cases.lock_trip_units import lock_trip_units
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.binding.order_cancellation import cancel_order_legs
from alert_hub.domain.models.trip_event import TripEvent

logger = structlog.get_logger(__name__)


class CancelOrder:
    """Отменяет задания заказа. Алерты по ним закрываются, если диаграмма 4.6 это позволяет.

    Алерт, на который уже отреагировали (acknowledged), по диаграмме авто-закрытием не закрывается:
    в его журнал пишется отмена заказа, а закроют его люди. FR-3 и FR-4 не привязаны к заданию и остаются.
    """

    def __init__(self, journal: RecordAlertEvent) -> None:
        self._journal = journal

    async def execute(self, store: TripEventStore, event: TripEvent) -> None:
        """Рейс неизвестен — событие только логируется: отменять нечего."""
        cancellation = event.cancellation
        if cancellation is None:
            return
        trip = await store.trips.find_by_tms_trip_id(event.tms_trip_id)
        if trip is None:
            logger.warning("order_cancelled_for_unknown_trip", tms_order_id=cancellation.tms_order_id)
            return
        orders = {leg.tms_order_id for leg in trip.legs if not leg.is_cancelled}
        if trip.snapshot_version > event.snapshot_version and cancellation.tms_order_id in orders:
            # Более новый снимок уже показал этот заказ действующим: отмену в TMS отменили.
            logger.info("order_cancelled_outdated", tms_order_id=cancellation.tms_order_id)
            return
        await lock_trip_units(store.units, trip, None)
        await store.trips.save_snapshot(cancel_order_legs(trip, cancellation))
        details = (("reason", "order_cancelled"), ("tms_order_id", cancellation.tms_order_id))
        alerts = [
            alert
            for alert in await store.alerts.list_open_by_trip(trip.id)
            if alert.criteria_snapshot.tms_order_id == cancellation.tms_order_id
        ]
        closing = AlertClosing(AlertEvent.ORDER_CANCELLED, cancellation.cancelled_at, details)
        await close_trip_alerts(self._journal, store, alerts, closing)
