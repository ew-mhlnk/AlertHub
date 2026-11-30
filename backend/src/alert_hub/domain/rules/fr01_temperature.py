"""FR-1: температура в камере вне диапазона из заказа дольше N минут; выход — с гистерезисом (ТЗ 4.1, 4.1.1)."""

from collections.abc import Sequence

from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.criteria import classify_range, reefer_leg
from alert_hub.domain.rules.rule import Observation, RuleContext, Subject


class TemperatureRule:
    """Проверяет каждую камеру отдельно (FR-17): нарушения в двух камерах — два алерта."""

    code = "FR-1"
    signals = frozenset({Signal.TEMPERATURE})
    requires_trip = True

    def observe(self, context: RuleContext) -> Sequence[Observation]:
        """Оценка каждого показания температуры камеры, указанной в заказе."""
        leg = reefer_leg(context)
        if leg is None:
            return ()
        observations = []
        for reading in context.readings:
            if reading.signal is not Signal.TEMPERATURE or reading.compartment is None or reading.numeric_value is None:
                continue
            criteria = leg.criteria_for(reading.compartment)
            if criteria is None or criteria.temp_min is None or criteria.temp_max is None or not criteria.range_set:
                continue  # Камеры, которых нет в заказе, не контролируются (4.1.1); 0..0 — не выставлено (D-9).
            verdict = classify_range(
                reading.numeric_value, criteria.temp_min, criteria.temp_max, context.settings.hysteresis
            )
            observations.append(Observation(Subject(compartment=reading.compartment), verdict, reading))
        return observations
