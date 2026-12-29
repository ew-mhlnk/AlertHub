"""Следующая ступень лестницы порогов молчания (ТЗ 10.1): «в рейсе 30 мин → диспетчер, 2 ч → менеджер;
вне рейса 1 день → диспетчер, 3 дня → техслужба».

Ступени и роли — из справочника liveness_thresholds своего контекста (в рейсе / вне рейса), поэтому одна
матрица recipient_rules не может их выразить. Каналы, SLA и обязательность реакции для новой роли берутся из
первой строки матрицы типа (FR-30): так новый получатель узнаёт об алерте так же, как первый. Дальше его
назначение живёт по обычным правилам этапов 3 и 4 (уведомления, SLA, реакции).
"""

from dataclasses import replace
from uuid import uuid4

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import LivenessStore
from alert_hub.application.use_cases.role_resolver import RoleQuery, RoleResolver
from alert_hub.application.use_cases.start_assignments import AssignmentStart, start_assignments
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.late_policy import Routing
from alert_hub.domain.journal.timeline import TimelineEntry
from alert_hub.domain.liveness.snapshot import SilenceLevelUp, is_open
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.notifications.assignment_plan import plan_assignments
from alert_hub.domain.notifications.recipient_rule import RecipientRule, first_level_rules

logger = structlog.get_logger(__name__)


class RaiseSilenceLevel:
    """Подключает роль ступени, если алерт до неё ещё не поднимался. Коммит — за вызывающим."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._roles = RoleResolver()

    async def execute(self, store: LivenessStore, level_up: SilenceLevelUp) -> int:
        """Возвращает, сколько получателей добавлено (0 — ступень уже была или некого назначить)."""
        alert = await store.alerts.lock(level_up.alert.id)
        threshold = level_up.threshold
        if alert is None or not is_open(alert):
            return 0
        current = await store.liveness_levels.level_of(alert.id)
        if current is not None and current >= threshold.level:
            return 0
        rule = await self._rule_for(store, alert, level_up)
        added = 0 if rule is None else await self._assign(store, alert, rule)
        # Ступень запоминается и тогда, когда никого не нашли: иначе пустая роль давала бы запись каждую минуту.
        await store.liveness_levels.save(alert.id, threshold.level, level_up.unit.context)
        details = (("reason", "silence_threshold"), ("level", str(threshold.level)), ("role", threshold.role.value),
                   ("threshold_sec", str(int(threshold.silence.total_seconds()))), ("added", str(added)))  # fmt: skip
        event = AlertEvent.LEVEL_ADDED if added else AlertEvent.NO_RECIPIENTS
        await store.timeline.append(TimelineEntry(uuid4(), alert.id, event.value, self._clock.now(), details=details))
        logger.warning("silence_level_reached", alert_id=str(alert.id), level=threshold.level,
                       role=threshold.role.value, added=added)  # fmt: skip
        return added

    async def _rule_for(self, store: LivenessStore, alert: Alert, level_up: SilenceLevelUp) -> RecipientRule | None:
        base = first_level_rules(await store.recipients.rules_for(alert.type_code))
        if not base:
            logger.error("silence_level_without_matrix", alert_id=str(alert.id), type_code=alert.type_code)
            return None
        return replace(base[0], level=level_up.threshold.level, role=level_up.threshold.role)

    async def _assign(self, store: LivenessStore, alert: Alert, rule: RecipientRule) -> int:
        now = self._clock.now()
        members = await self._roles.members(store.recipients, RoleQuery(alert, rule.role, now))
        planned = plan_assignments((rule,), {rule.role: members})
        alert_type = await store.alert_types.get(alert.type_code)
        hours = None if alert_type is None else alert_type.working_hours
        created = await start_assignments(store, AssignmentStart(alert.id, now, Routing.NORMAL, hours), planned)
        return len(created)
