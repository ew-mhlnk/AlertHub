"""Подготовка сводки: несколько отложенных уведомлений одному сотруднику — одним сообщением (AGENTS 4, п. 26).

Каждая строка сводки несёт свою одноразовую ссылку реакции: в сводке нет кнопок, а ответить нужно
по каждому алерту отдельно (FR-31, FR-34). Алерты, закрытые за время ожидания, в сводку не попадают.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from alert_hub.application.ports.notification_channel import Notification
from alert_hub.application.ports.notifications import NotificationParameters, NotificationStore
from alert_hub.application.use_cases.notification_jobs import DigestTask
from alert_hub.application.use_cases.notification_target import (
    DeliveryTarget,
    Dispatch,
    NotificationContext,
    load_notification_context,
    not_sendable,
    preparation_problem,
)
from alert_hub.application.use_cases.prepare_notification import PreparationDependencies
from alert_hub.domain.notifications.address_mask import mask_address
from alert_hub.domain.notifications.addressing import channel_address
from alert_hub.domain.notifications.message_values import MessageContext, digest_line
from alert_hub.domain.notifications.template import MessageTemplate, TemplatePurpose, render_template


@dataclass(frozen=True, slots=True)
class DigestMember:
    """Одно назначение в сводке и получатель для журнала доставки."""

    assignment_id: UUID
    target: DeliveryTarget


@dataclass(frozen=True, slots=True)
class PreparedDigest:
    """Готовая сводка: кого она касается и что отправить."""

    members: tuple[DigestMember, ...]
    dispatch: Dispatch

    @property
    def assignment_ids(self) -> tuple[UUID, ...]:
        """Состав сводки — его несёт повтор после временного сбоя."""
        return tuple(member.assignment_id for member in self.members)


class PrepareDigest:
    """Собирает сводку или возвращает None, если все её алерты уже закрыты."""

    def __init__(self, dependencies: PreparationDependencies) -> None:
        self._deps = dependencies

    async def execute(self, task: DigestTask) -> PreparedDigest | None:
        """Ссылки реакции коммитятся до отправки, как и у обычного уведомления."""
        parameters = await self._deps.parameters.load()
        async with self._deps.unit_of_work() as store:
            contexts = await _contexts(store, task)
            if not contexts:
                return None
            prepared = await self._build(store, contexts, task, parameters)
            await store.commit()
            return prepared

    async def _build(
        self, store: NotificationStore, contexts: Sequence[NotificationContext], task: DigestTask,
        parameters: NotificationParameters,
    ) -> PreparedDigest:  # fmt: skip
        address = channel_address(contexts[0].employee, task.channel)
        masked = mask_address(address) if address else None
        members = tuple(DigestMember(context.assignment.id, context.target(masked)) for context in contexts)
        sender = self._deps.channels.get(task.channel)
        template = await store.templates.find(None, TemplatePurpose.DIGEST, task.channel)
        problem = preparation_problem(sender, address, template is not None)
        if problem is not None or sender is None or address is None or template is None:
            return PreparedDigest(members, not_sendable(problem))
        lines = [await self._line(store, context, parameters) for context in contexts]
        notification = _notification(contexts[0], address, template, lines)
        return PreparedDigest(members, Dispatch(notification, sender))

    async def _line(
        self, store: NotificationStore, context: NotificationContext, parameters: NotificationParameters
    ) -> str:
        url = await self._deps.links.issue(store, context.assignment.id, parameters.link_ttl)
        return digest_line(MessageContext(context.alert, context.alert_type.title, parameters.zone, url))


async def _contexts(store: NotificationStore, task: DigestTask) -> list[NotificationContext]:
    assignment_ids = task.assignment_ids or tuple(
        await store.deliveries.awaiting_digest(task.employee_id, task.channel)
    )
    contexts: list[NotificationContext] = []
    for assignment_id in assignment_ids:
        context = await load_notification_context(store, assignment_id)
        if context is not None:
            contexts.append(context)
    return contexts


def _notification(
    first: NotificationContext, address: str, template: MessageTemplate, lines: list[str]
) -> Notification:
    rendered = render_template(template, {"alert_count": str(len(lines)), "alert_lines": "\n".join(lines)})
    # Канал требует алерт и назначение для журнала и заголовков; берём первый — сводка одна на всех.
    return Notification(
        alert_id=first.alert.id,
        assignment_id=first.assignment.id,
        address=address,
        subject=rendered.subject,
        text=rendered.body,
    )
