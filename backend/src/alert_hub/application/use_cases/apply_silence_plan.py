"""Выполнить план проверки молчания: каждое действие — своя транзакция (FR-8…FR-10, FR-16).

Сбой одного действия (например, параллельное изменение алерта) не мешает остальным: оно повторится
на следующей проверке, а повтор безопасен — открытие идёт по dedup_key, ступени запоминаются.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import LivenessStore, LivenessUnitOfWorkFactory
from alert_hub.application.use_cases.open_silence_alert import OpenSilenceAlert
from alert_hub.application.use_cases.raise_silence_level import RaiseSilenceLevel
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.lifecycle import can_apply
from alert_hub.domain.liveness.snapshot import SilenceLevelUp, SilenceOpening, SilencePlan, SilenceResolution

logger = structlog.get_logger(__name__)

Action = Callable[[LivenessStore], Awaitable[object]]


@dataclass(frozen=True, slots=True)
class SilenceActions:
    """Сценарии, которыми выполняется план."""

    opener: OpenSilenceAlert
    levels: RaiseSilenceLevel
    journal: RecordAlertEvent


@dataclass(frozen=True, slots=True)
class AppliedPlan:
    """Сколько действий выполнено и сколько упало (повторятся на следующей проверке)."""

    opened: int = 0
    resolved: int = 0
    raised: int = 0
    failed: int = 0


class ApplySilencePlan:
    """Открывает, закрывает и поднимает ступени алертов молчания."""

    def __init__(self, unit_of_work: LivenessUnitOfWorkFactory, actions: SilenceActions, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._actions = actions
        self._clock = clock

    async def execute(self, plan: SilencePlan) -> AppliedPlan:
        """Выполняет закрытия, затем открытия, затем ступени."""
        resolved = [await self._run(self._resolver(item)) for item in plan.resolutions]
        opened = [await self._run(self._bind_open(item)) for item in plan.openings]
        raised = [await self._run(self._bind_level(item)) for item in plan.level_ups]
        everything = (*resolved, *opened, *raised)
        return AppliedPlan(
            opened=sum(1 for done in opened if done),
            resolved=sum(1 for done in resolved if done),
            raised=sum(1 for done in raised if done),
            failed=sum(1 for done in everything if done is None),
        )

    async def _run(self, action: Action) -> bool | None:
        # None — действие упало; True / False — выполнено (сделало что-то или нечего было делать).
        try:
            async with self._unit_of_work() as unit_of_work:
                result = await action(unit_of_work)
                await unit_of_work.commit()
        except Exception:  # одно упавшее действие не останавливает проверку остальных трекеров
            logger.exception("silence_action_failed")
            return None
        return bool(result)

    def _bind_open(self, opening: SilenceOpening) -> Action:
        return lambda store: self._actions.opener.execute(store, opening)

    def _bind_level(self, level_up: SilenceLevelUp) -> Action:
        return lambda store: self._actions.levels.execute(store, level_up)

    def _resolver(self, resolution: SilenceResolution) -> Action:
        async def resolve(store: LivenessStore) -> bool:
            alert = await store.alerts.lock(resolution.alert.id)
            if alert is None or not can_apply(alert.status, AlertEvent.AUTO_RESOLVED):
                return False
            details = (("reason", resolution.reason),)
            change = AlertChange(alert, AlertEvent.AUTO_RESOLVED, self._clock.now(), details)
            await self._actions.journal.execute(store, change)
            return True

        return resolve
