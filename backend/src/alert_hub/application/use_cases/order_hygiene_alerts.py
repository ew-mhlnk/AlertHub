"""Гигиена заказа: просьбы менеджеру рейса заполнить режим и диапазон, даты, координаты точек (D-9, D-14).

В TMS незаполненная температура приходит нулями, и правила FR-1/FR-1a по такой камере не проверяются, чтобы
не будить людей ложными алертами. Без координат точки так же молчит FR-2. Вместо них менеджер получает просьбу
заполнить поле. Она закрывается сама, когда очередной снимок придёт заполненным, даже если менеджер уже нажал
«Принял». По температуре и датам алерт один на рейс, по координатам — один на точку, а не на каждый заказ.
"""

from alert_hub.application.ports.rules_store import RulesParametersSource, TechnicalAlertStore
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, Resolving, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.technical_types import TECH_TRIP_DATES, TECH_TRIP_POINT, TECH_TRIP_TEMP
from alert_hub.domain.binding.order_hygiene import find_order_gaps
from alert_hub.domain.models.trip import Trip
from alert_hub.domain.models.trip_event import TripSnapshot

FILLED = "order_filled"
"""Причина авто-закрытия: поле заполнили, рейс закрыт или заказ выполнен."""


class OrderHygieneAlerts:
    """Открывает просьбы, пока в заказах открытого рейса не хватает полей, и закрывает, когда их заполнили."""

    def __init__(self, technical_alerts: RaiseTechnicalAlert, parameters: RulesParametersSource) -> None:
        self._technical_alerts = technical_alerts
        self._parameters = parameters

    async def check(self, store: TechnicalAlertStore, trip: Trip, snapshot: TripSnapshot) -> None:
        """Проверка по свежему снимку рейса. Повторный снимок с той же проблемой журнал не засоряет."""
        gaps = find_order_gaps(trip, snapshot, (await self._parameters.load()).order_hygiene_from)
        await self._check_orders(store, trip, TECH_TRIP_TEMP, gaps.temperature)
        await self._check_orders(store, trip, TECH_TRIP_DATES, gaps.dates)
        for key in gaps.settled_points:
            await self._resolve(store, _point_values(trip, key))
        for gap in gaps.points:
            details = (("tms_point", gap.key), ("point_kind", gap.kind.value))
            issue = TechnicalIssue(_point_values(trip, gap.key), details, trip.id, False, gap.tms_order_id)
            await self._technical_alerts.execute(store, issue)

    async def _check_orders(
        self, store: TechnicalAlertStore, trip: Trip, type_code: str, order_ids: tuple[str, ...]
    ) -> None:
        values = DedupValues(type_code=type_code, trip_id=trip.tms_trip_id)
        if not order_ids:
            await self._resolve(store, values)
            return
        orders = ", ".join(dict.fromkeys(order_ids))
        issue = TechnicalIssue(values, (("tms_order_ids", orders),), trip.id, False, orders)
        await self._technical_alerts.execute(store, issue)

    async def _resolve(self, store: TechnicalAlertStore, values: DedupValues) -> None:
        await self._technical_alerts.resolve(store, values, Resolving(FILLED, even_acknowledged=True))


def _point_values(trip: Trip, key: str) -> DedupValues:
    return DedupValues(type_code=TECH_TRIP_POINT, trip_id=trip.tms_trip_id, point=key)
