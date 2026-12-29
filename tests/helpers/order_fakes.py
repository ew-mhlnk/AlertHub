"""Подделка TmsOrderRepository (D-18): заказы — в InMemoryNotifications, рейсы — в InMemoryRules."""

from dataclasses import replace

from alert_hub.application.ports.tms import TmsOrder
from alert_hub.domain.models.trip import TRIP_OPEN
from helpers.notification_fakes import InMemoryNotifications
from helpers.rules_fakes import InMemoryRules


class FakeTmsOrders:
    """Заказы вне рейсов в памяти."""

    def __init__(self, store: InMemoryNotifications, rules: InMemoryRules) -> None:
        self.store = store
        self.rules = rules

    async def find(self, tms_order_id: str) -> TmsOrder | None:
        return self.store.orders.get(tms_order_id)

    async def save(self, order: TmsOrder) -> bool:
        known = self.store.orders.get(order.tms_order_id)
        if known is not None and known.snapshot_version >= order.snapshot_version:
            return False
        manager_id = order.manager_id or (known.manager_id if known else None)
        self.store.orders[order.tms_order_id] = replace(order, manager_id=manager_id)
        return True

    async def is_in_open_trip(self, tms_order_id: str) -> bool:
        trips = [trip for trip in self.rules.trips.values() if trip.status == TRIP_OPEN]
        return any(leg.tms_order_id == tms_order_id and not leg.is_cancelled for trip in trips for leg in trip.legs)
