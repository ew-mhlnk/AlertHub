"""Реакция кнопкой в Telegram или Viber (FR-33; AGENTS 4, пп. 17, 21).

Кнопка несёт id назначения и реакцию. Нажавший сопоставляется с сотрудником по ExternalIdentity
(chat_id Telegram, ID Viber), и реакция принимается, только если назначение — его.
Переслать сообщение с кнопками другому человеку не поможет: чужое нажатие отклоняется.
"""

from dataclasses import dataclass
from uuid import UUID

from alert_hub.application.ports.notifications import NotificationUnitOfWorkFactory
from alert_hub.application.use_cases.record_reaction import ReactionCommand, ReactionOutcome, RecordReaction
from alert_hub.domain.alerts.errors import NotRecipientError
from alert_hub.domain.alerts.statuses import Reaction, ReactionSource
from alert_hub.domain.journal.timeline import Actor, ActorType
from alert_hub.domain.models.enums import IdentitySystem

_SOURCES: dict[IdentitySystem, ReactionSource] = {
    IdentitySystem.TELEGRAM: ReactionSource.TELEGRAM,
    IdentitySystem.VIBER: ReactionSource.VIBER,
    IdentitySystem.TRUCKOFFICE: ReactionSource.TRUCKOFFICE,
}


@dataclass(frozen=True, slots=True)
class MessengerReaction:
    """Нажатие кнопки: кто нажал (ID в мессенджере), на каком назначении и какую реакцию."""

    system: IdentitySystem
    external_id: str
    assignment_id: UUID
    reaction: Reaction


class ReactViaMessenger:
    """Проверяет, что нажал получатель, и применяет реакцию."""

    def __init__(self, unit_of_work: NotificationUnitOfWorkFactory, record: RecordReaction) -> None:
        self._unit_of_work = unit_of_work
        self._record = record

    async def execute(self, pressed: MessengerReaction) -> ReactionOutcome:
        """Ошибки — как у RecordReaction; чужое нажатие — NotRecipientError."""
        source = _SOURCES.get(pressed.system)
        if source is None:
            raise NotRecipientError("Кнопки этой системы не поддерживаются")
        async with self._unit_of_work() as store:
            employee = await store.employees.find_by_external_id(pressed.system, pressed.external_id)
            assignment = await store.assignments.get_assignment(pressed.assignment_id)
            if employee is None or assignment is None or assignment.employee_id != employee.id:
                raise NotRecipientError("Нажавший не получатель этого алерта")
            actor = Actor(ActorType.SYSTEM, source.value)
            command = ReactionCommand(assignment.alert_id, employee.id, pressed.reaction, source, actor)
            outcome = await self._record.execute(store, command)
            await store.commit()
        return outcome
