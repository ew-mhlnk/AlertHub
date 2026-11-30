"""Сцена этапа 4 поверх подделок: лестница уровней, таймеры SLA и их исполнитель — собраны как в воркере."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.escalation_assembly import build_escalate_assignment
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.application.use_cases.record_reaction import ReactionCommand, RecordReaction
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert
from alert_hub.domain.alerts.statuses import ClosingPolicy, LatePolicy, Reaction, ReactionSource
from alert_hub.domain.journal.timeline import SYSTEM_ACTOR
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.recipient_rule import RecipientRule
from alert_hub.domain.notifications.template import MessageTemplate, TemplatePurpose
from alert_hub.workers.notification_wiring import build_escalation_handlers
from helpers.ingestion_fakes import NOW, FixedClock
from helpers.notification_stack import TEST_TYPE, NotificationScene
from helpers.rules_builders import alert_type as build_alert_type
from helpers.rules_builders import settings

LADDER = (RecipientRole.DISPATCHER, RecipientRole.SECURITY, RecipientRole.TECH)
"""Три уровня лестницы теста (как водитель → менеджер → диспетчер в FR-41, но роли из role_assignments)."""
SLA_SEC = 900


@dataclass(frozen=True, slots=True)
class AlertOptions:
    """Параметры типа тестового алерта."""

    policy: ClosingPolicy = ClosingPolicy.ALL_REQUIRED
    notify_all_levels: bool = False
    late: bool = False
    late_policy: LatePolicy = LatePolicy.ESCALATE_NORMALLY


class EscalationScene(NotificationScene):
    """NotificationScene + матрица из нескольких уровней и исполнитель таймеров эскалации."""

    def __post_init__(self) -> None:
        super().__post_init__()
        for channel in Channel:
            silent = MessageTemplate("Закрыт: {alert_title}", "Отвечать не нужно: {alert_title}")
            self.notifications.templates[(TemplatePurpose.SILENT_RESOLVE, channel)] = silent

    def ladder(self, *people: tuple[str, ...], required: bool = True) -> list[list[UUID]]:
        """Уровень i — роль LADDER[i] и сотрудники people[i]; канал mail, SLA 15 минут (FR-41)."""
        rules, levels = [], []
        for level, names in enumerate(people):
            role = LADDER[level]
            levels.append(self.recipients(role, *names))
            rules.append(RecipientRule(TEST_TYPE, level, role, SLA_SEC, required, (Channel.MAIL,)))
        self.notifications.rules[TEST_TYPE] = rules
        return levels

    async def open_escalating(self, options: AlertOptions | None = None) -> Alert:
        """Новый алерт тестового типа с выбранными политиками (по умолчанию — обычный маршрут)."""
        options = options or AlertOptions()
        kind = build_alert_type(
            TEST_TYPE,
            settings(),
            closing_policy=options.policy,
            notify_all_levels=options.notify_all_levels,
            late_policy=options.late_policy,
        )
        self.store.rules.alert_types[TEST_TYPE] = kind
        clock = FixedClock()
        new_alert = NewAlert(kind, f"{TEST_TYPE}:{uuid4()}", NOW, 1, late=options.late, unit_id="U-1")
        async with self.store.unit_of_work() as store:
            alert = await OpenAlert(clock, AssignRecipients(clock), RecordAlertEvent(clock)).execute(
                store, new_alert, ()
            )
            await store.commit()
        return alert

    async def record(self, alert_id: UUID, event: AlertEvent) -> Alert:
        """Записывает событие алерта, как это делают правила (авто-закрытие) или консоль."""
        async with self.store.unit_of_work() as store:
            alert = await store.alerts.lock(alert_id)
            assert alert is not None
            changed = await RecordAlertEvent(FixedClock()).execute(store, AlertChange(alert, event, NOW))
            await store.commit()
        return changed

    async def run_timers(self) -> int:
        """Выполняет наступившие таймеры SLA, как цикл эскалаций воркера (EscalationScheduler)."""
        handlers = build_escalation_handlers(self.store.unit_of_work, FixedClock())
        return await RunDueJobs(self.store.unit_of_work, handlers, FixedClock()).execute(50)

    async def react(self, assignment: AlertAssignment, reaction: Reaction) -> None:
        """Реакция получателя через общий сценарий RecordReaction (как из API, ссылки или кнопки)."""
        clock = FixedClock()
        journal = RecordAlertEvent(clock)
        record = RecordReaction(journal, build_escalate_assignment(journal, clock), clock)
        command = ReactionCommand(
            assignment.alert_id, assignment.employee_id, reaction, ReactionSource.API, SYSTEM_ACTOR
        )
        async with self.store.unit_of_work() as store:
            await record.execute(store, command)
            await store.commit()

    def by_level(self, alert_id: UUID, level: int) -> list[AlertAssignment]:
        return [item for item in self.assignments(alert_id) if item.level == level]
