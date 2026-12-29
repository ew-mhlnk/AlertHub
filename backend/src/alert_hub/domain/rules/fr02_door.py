"""FR-2: дверь открыта вне геозоны погрузки/выгрузки заказа; авто-закрытие при закрытии двери (ТЗ 4.1)."""

from collections.abc import Sequence

from alert_hub.domain.binding.geo import is_inside
from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.models.trip import GeoPoint, TripLeg
from alert_hub.domain.rules.rule import Observation, RuleContext, Subject, Verdict

DOOR_OPEN = "open"


class DoorRule:
    """Открытие в геозонах погрузки и выгрузки активного задания — норма (ТЗ 10.1).

    Открытие без координат считается нарушением: доказать, что машина на площадке, нечем,
    а пропустить открытие в пути (риск кражи) хуже ложной тревоги. Но если в TMS нет координат самой точки
    загрузки или выгрузки, нарушение не доказать никогда: открытие пропускаем, а менеджер получает
    TECH-TRIP-POINT «заполните точку» (D-13).
    """

    code = "FR-2"
    signals = frozenset({Signal.DOOR})
    requires_trip = True

    def observe(self, context: RuleContext) -> Sequence[Observation]:
        """Оценка каждого события двери."""
        if context.binding is None or context.binding.leg is None:
            return ()
        leg = context.binding.leg
        observations = []
        for reading in context.readings:
            if reading.signal is not Signal.DOOR:
                continue
            is_outside = _is_open_outside(leg, reading)
            if is_outside and not leg.points_known:
                continue
            verdict = Verdict.VIOLATION if is_outside else Verdict.NORMAL
            observations.append(Observation(Subject(), verdict, reading))
        return observations


def _is_open_outside(leg: TripLeg, reading: Reading) -> bool:
    if reading.state_value != DOOR_OPEN:
        return False
    if reading.lat is None or reading.lon is None:
        return True
    point = GeoPoint(lat=reading.lat, lon=reading.lon)
    return not any(is_inside(geofence, point) for geofence in leg.geofences)
