"""Гигиена заказа: просьбы менеджеру заполнить режим и диапазон, даты, координаты точек (D-9, D-14, D-18).

В TMS незаполненная температура приходит нулями, и правила FR-1/FR-1a по такой камере не проверяются, чтобы
не будить людей ложными алертами. Без координат точки так же молчит FR-2. Вместо них менеджер получает просьбу
заполнить поле. Она закрывается сама, когда поле заполнено, даже если менеджер уже нажал «Принял».
Просьба о температуре и датах — одна на заказ: заказ вышел в рейс, а просьба осталась той же.
По координатам — одна на точку, а не на каждый заказ.
"""

from collections.abc import Iterable, Sequence

from alert_hub.application.ports.rules_store import RulesParametersSource, TechnicalAlertStore
from alert_hub.application.ports.tms import TripEventStore
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, Resolving, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.technical_types import TECH_TRIP_DATES, TECH_TRIP_POINT, TECH_TRIP_TEMP
from alert_hub.domain.binding.order_hygiene import (
    OrderUnderCheck,
    PointGap,
    find_order_gaps,
    trip_orders,
    unselected_point_keys,
    waiting_order,
)
from alert_hub.domain.models.order_event import OrderState
from alert_hub.domain.models.trip import Trip
from alert_hub.domain.models.trip_event import LegSnapshot, TripSnapshot

FILLED = "order_filled"
"""Причина авто-закрытия: поле заполнили, рейс закрыт или заказ выполнен."""


class OrderHygieneAlerts:
    """Открывает просьбы, пока в заказе не хватает полей, и закрывает, когда их заполнили."""

    def __init__(self, technical_alerts: RaiseTechnicalAlert, parameters: RulesParametersSource) -> None:
        self._technical_alerts = technical_alerts
        self._parameters = parameters

    async def check_trip(self, store: TechnicalAlertStore, trip: Trip, snapshot: TripSnapshot) -> None:
        """Проверка по свежему снимку рейса. Повторный снимок с той же проблемой журнал не засоряет."""
        await self._check(store, trip_orders(trip, snapshot), trip)

    async def check_waiting(self, store: TechnicalAlertStore, order: LegSnapshot) -> None:
        """Проверка заказа, который ещё не в рейсе: просьбу получает менеджер заказа (D-18)."""
        mode_codes = (await self._parameters.load()).reefer_mode_codes
        await self._check(store, (waiting_order(order, mode_codes),), None)

    async def settle_order(self, store: TechnicalAlertStore, tms_order_id: str) -> None:
        """Заказ отменён или удалён: просьбы по нему больше не нужны. Просьба по точке остаётся: точка общая."""
        for type_code in (TECH_TRIP_TEMP, TECH_TRIP_DATES):
            await self._resolve(store, DedupValues(type_code, order_id=tms_order_id))
        for key in unselected_point_keys(tms_order_id):
            await self._resolve(store, DedupValues(TECH_TRIP_POINT, point=key))

    async def settle_left(self, store: TripEventStore, tms_order_ids: Iterable[str]) -> None:
        """Заказы ушли из рейса. Просьба остаётся у тех, что снова ждут рейса или едут в другом (D-11, D-18)."""
        for order_id in sorted(set(tms_order_ids)):
            order = await store.tms_orders.find(order_id)
            is_waiting = order is not None and order.state is OrderState.WAITING
            if not is_waiting and not await store.tms_orders.is_in_open_trip(order_id):
                await self.settle_order(store, order_id)

    async def _check(self, store: TechnicalAlertStore, orders: Sequence[OrderUnderCheck], trip: Trip | None) -> None:
        gaps = find_order_gaps(orders, (await self._parameters.load()).order_hygiene_from)
        for type_code, settled in ((TECH_TRIP_TEMP, gaps.settled_temperature), (TECH_TRIP_DATES, gaps.settled_dates)):
            for order_id in settled:
                await self._resolve(store, DedupValues(type_code, order_id=order_id))
        for key in gaps.settled_points:
            await self._resolve(store, DedupValues(TECH_TRIP_POINT, point=key))
        for type_code, missing in ((TECH_TRIP_TEMP, gaps.temperature), (TECH_TRIP_DATES, gaps.dates)):
            for order_id in missing:
                await self._technical_alerts.execute(store, _order_issue(type_code, order_id, trip))
        for gap in gaps.points:
            await self._technical_alerts.execute(store, _point_issue(gap, trip))

    async def _resolve(self, store: TechnicalAlertStore, values: DedupValues) -> None:
        await self._technical_alerts.resolve(store, values, Resolving(FILLED, even_acknowledged=True))


def _order_issue(type_code: str, tms_order_id: str, trip: Trip | None) -> TechnicalIssue:
    values = DedupValues(type_code, trip_id=trip.tms_trip_id if trip else None, order_id=tms_order_id)
    details = (("tms_order_id", tms_order_id),)
    return TechnicalIssue(values, details, trip.id if trip else None, False, tms_order_id)


def _point_issue(gap: PointGap, trip: Trip | None) -> TechnicalIssue:
    values = DedupValues(TECH_TRIP_POINT, trip_id=trip.tms_trip_id if trip else None, point=gap.key)
    details = (("tms_point", gap.key), ("point_kind", gap.kind.value))
    return TechnicalIssue(values, details, trip.id if trip else None, False, gap.tms_order_id)
