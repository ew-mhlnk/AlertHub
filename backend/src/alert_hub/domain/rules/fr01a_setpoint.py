"""FR-1a: setpoint камеры отличается от setpoint заказа больше допуска дольше N минут (ТЗ 4.1, 4.1.1)."""

from collections.abc import Sequence

from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.criteria import reefer_leg
from alert_hub.domain.rules.rule import Observation, RuleContext, Subject, Verdict


class SetpointRule:
    """Неверный setpoint — ранний сигнал: установка ещё держит груз, но скоро погонит его к неверному значению.

    Задержка N (trigger_delay_sec) даёт водителю время выставить setpoint на погрузке.
    """

    code = "FR-1a"
    signals = frozenset({Signal.SETPOINT})
    requires_trip = True

    def observe(self, context: RuleContext) -> Sequence[Observation]:
        """Оценка каждого setpoint камеры, указанной в заказе."""
        leg = reefer_leg(context)
        if leg is None:
            return ()
        observations = []
        for reading in context.readings:
            if reading.signal is not Signal.SETPOINT or reading.compartment is None or reading.numeric_value is None:
                continue
            criteria = leg.criteria_for(reading.compartment)
            if criteria is None or criteria.setpoint is None or not criteria.setpoint_set:
                continue  # setpoint не выставлен в заказе (D-9): сравнивать не с чем
            tolerance = criteria.setpoint_tolerance
            if tolerance is None:
                tolerance = context.settings.setpoint_tolerance
            is_wrong = abs(reading.numeric_value - criteria.setpoint) > tolerance
            verdict = Verdict.VIOLATION if is_wrong else Verdict.NORMAL
            observations.append(Observation(Subject(compartment=reading.compartment), verdict, reading))
        return observations
