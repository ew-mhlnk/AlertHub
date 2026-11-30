"""Повторный прогон правил по показаниям, уже привязанным к рейсу (AGENTS 4, п. 20).

Первые показания рейса часто приходят раньше trip.opened (пауза Debouncer, поздняя смена статуса
в TMS). Alert Hub хранит все показания, поэтому после открытия рейса или смены прицепа и критериев
правила заново проходят по ним. Дублей нет благодаря dedup_key и проверке «нарушение уже давало алерт».
"""

from alert_hub.application.ports.rules_store import RulesStore
from alert_hub.application.use_cases.evaluate_rules import EvaluateRules, ReadingBatch
from alert_hub.domain.models.trip import Trip


class ReevaluateTrip:
    """Прогоняет все правила по каждому периоду трекера рейса."""

    def __init__(self, evaluate_rules: EvaluateRules) -> None:
        self._evaluate_rules = evaluate_rules

    async def execute(self, store: RulesStore, trip: Trip) -> None:
        """Окно каждого периода оценивается на момент его последнего показания."""
        for period in trip.unit_periods:
            latest = await store.readings.latest_recorded_at(period.unit_id, period.valid_from, period.valid_to)
            if latest is None:
                continue
            await self._evaluate_rules.execute(
                store, ReadingBatch(unit_id=period.unit_id, recorded_at=latest, rerun=True)
            )
