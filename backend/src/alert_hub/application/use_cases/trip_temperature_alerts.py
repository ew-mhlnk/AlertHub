"""TECH-TRIP-TEMP «Рефрейс без температуры»: менеджер не выставил температуру в заказе (D-9; ТЗ 4.1.1).

В TMS незаполненная температура приходит нулями, и правила FR-1/FR-1a по такой камере не проверяются, чтобы
не будить людей ложными алертами. Вместо них менеджер рейса получает просьбу выставить температуру. Алерт
закрывается сам, когда очередной снимок рейса из TMS придёт с температурой (или рейс закроется).
"""

from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.technical_types import TECH_TRIP_TEMP
from alert_hub.domain.models.trip import TRIP_OPEN, Trip

TEMPERATURE_SET = "temperature_set"
"""Причина авто-закрытия: в заказе появилась температура, рейс закрыт или задание больше не рефное."""


class TripTemperatureAlerts:
    """Открывает алерт, пока у открытого рейса есть рефзадание без температуры, и закрывает, когда её выставили."""

    def __init__(self, technical_alerts: RaiseTechnicalAlert) -> None:
        self._technical_alerts = technical_alerts

    async def check(self, store: TechnicalAlertStore, trip: Trip) -> None:
        """Проверка по свежему снимку рейса. Повторный снимок с той же проблемой журнал не засоряет."""
        values = DedupValues(type_code=TECH_TRIP_TEMP, trip_id=trip.tms_trip_id)
        missing = [leg for leg in trip.legs if leg.temperature_missing] if trip.status == TRIP_OPEN else []
        if not missing:
            await self._technical_alerts.resolve(store, values, TEMPERATURE_SET)
            return
        details = (
            ("tms_order_ids", ", ".join(leg.tms_order_id for leg in missing)),
            ("tms_leg_ids", ", ".join(leg.tms_leg_id for leg in missing)),
        )
        issue = TechnicalIssue(values, details, trip_id=trip.id, record_repeat=False)
        await self._technical_alerts.execute(store, issue)
