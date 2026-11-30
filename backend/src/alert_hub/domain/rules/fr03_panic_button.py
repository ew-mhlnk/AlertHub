"""FR-3: тревожная кнопка, событие triggered; закрывается только вручную (ТЗ 4.1)."""

from collections.abc import Sequence

from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.rule import Observation, RuleContext
from alert_hub.domain.rules.trigger_events import trigger_observations


class PanicButtonRule:
    """Проверяется и вне рейса: тогда алерт по трекеру (ключ {type_code}:unit:{unit_id}, AGENTS 4, п. 1)."""

    code = "FR-3"
    signals = frozenset({Signal.PANIC_BUTTON})
    requires_trip = False

    def observe(self, context: RuleContext) -> Sequence[Observation]:
        """Оценка каждого события кнопки."""
        return trigger_observations(context.readings, Signal.PANIC_BUTTON)
