"""FR-1b: режим установки (постоянный / старт-стоп, один на все камеры) не совпадает с заданием рейса (ТЗ 4.1.1)."""

from collections.abc import Sequence

from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.criteria import reefer_leg
from alert_hub.domain.rules.rule import Observation, RuleContext, Subject, Verdict


class ReeferModeRule:
    """Режим один на установку, поэтому объект нарушения — вся установка (ключ с «c-», AGENTS 4, п. 1)."""

    code = "FR-1b"
    signals = frozenset({Signal.REEFER_MODE})
    requires_trip = True

    def observe(self, context: RuleContext) -> Sequence[Observation]:
        """Оценка каждого показания режима. Неизвестный по справочнику код REGIMHOU — правило не проверяется."""
        leg = reefer_leg(context)
        if leg is None or leg.reefer_mode is None:
            return ()
        expected = leg.reefer_mode.value
        observations = []
        for reading in context.readings:
            if reading.signal is not Signal.REEFER_MODE or reading.state_value is None:
                continue
            verdict = Verdict.NORMAL if reading.state_value == expected else Verdict.VIOLATION
            observations.append(Observation(Subject(), verdict, reading))
        return observations
