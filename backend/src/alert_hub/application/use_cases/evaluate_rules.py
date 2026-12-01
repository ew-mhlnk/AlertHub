"""Прогон правил по окну показаний трекера (ТЗ 3.2 Rules, 5.3; FR-12; AGENTS 4, пп. 6, 20).

Окно строится по recorded_at вокруг нового показания и ограничено рейсом и заданием, к которым
показание привязано (Binding). Правила видят и уже сохранённые показания, поэтому опоздавшее
сообщение встаёт на своё место во времени.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.application.ports.rules_store import ReadingWindow, RulesParametersSource, RulesStore
from alert_hub.application.use_cases.apply_rule_decision import ApplyRuleDecision, RuleOutcome
from alert_hub.domain.binding.trip_binding import TripBinding, bind
from alert_hub.domain.models.reading import Signal
from alert_hub.domain.rules.episodes import evaluate
from alert_hub.domain.rules.rule import Rule, RuleContext


@dataclass(frozen=True, slots=True)
class ReadingBatch:
    """Повод прогнать правила: новые показания трекера (одно сообщение) или повторный прогон рейса.

    rerun = True — повторный прогон после trip.opened / trip.updated (AGENTS 4, п. 20): запускаются все
    правила, а не только те, чьи сигналы пришли.
    """

    unit_id: str
    recorded_at: datetime
    message_ids: frozenset[UUID] = frozenset()
    signals: frozenset[Signal] = frozenset()
    rerun: bool = False


@dataclass(frozen=True, slots=True)
class _Scope:
    binding: TripBinding | None
    since: datetime
    until: datetime | None


class EvaluateRules:
    """Запускает правила, тип которых есть в справочнике и активен, и применяет их решения."""

    def __init__(self, rules: Sequence[Rule], apply: ApplyRuleDecision, parameters: RulesParametersSource) -> None:
        self._rules = tuple(rules)
        self._apply = apply
        self._parameters = parameters

    async def execute(self, store: RulesStore, batch: ReadingBatch) -> None:
        """Прогоняет правила в текущей транзакции."""
        scope = await self._scope(store, batch)
        alert_types = await store.alert_types.load_active()
        for rule in self._rules:
            alert_type = alert_types.get(rule.code)
            if alert_type is None or not _should_run(rule, batch, scope.binding):
                continue
            window = ReadingWindow(batch.unit_id, rule.signals, scope.since, scope.until)
            readings = await store.readings.window(window)
            context = RuleContext(batch.unit_id, readings, alert_type.rule_settings, scope.binding)
            for decision in evaluate(rule, context):
                outcome = RuleOutcome(alert_type, decision, batch.unit_id, scope.binding, batch.message_ids)
                await self._apply.execute(store, outcome)

    async def _scope(self, store: RulesStore, batch: ReadingBatch) -> _Scope:
        since = batch.recorded_at - (await self._parameters.load()).window_for(batch.rerun)
        trip = await store.trips.find_for_unit_at(batch.unit_id, batch.recorded_at)
        binding = bind(trip, batch.unit_id, batch.recorded_at) if trip is not None else None
        if binding is not None:
            return _Scope(binding, max(since, binding.window_from), binding.window_to)
        released_at = await store.trips.unit_released_at(batch.unit_id, batch.recorded_at)
        if released_at is not None:
            since = max(since, released_at)
        return _Scope(None, since, None)


def _should_run(rule: Rule, batch: ReadingBatch, binding: TripBinding | None) -> bool:
    if rule.requires_trip and (binding is None or binding.leg is None):
        return False
    return batch.rerun or bool(rule.signals & batch.signals)
