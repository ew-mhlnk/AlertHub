"""Подготовка уведомления к отправке: проверки, адрес, шаблон, одноразовая ссылка реакции (FR-33, FR-34, FR-53).

Всё читается и пишется в одной короткой транзакции до вызова внешнего канала (AGENTS 3, п. 10).
Алерт уже закрыт или получатель уже ответил — отправка не нужна. Шторм алертов — уведомление уходит в сводку.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notification_channel import Notification, NotificationChannel
from alert_hub.application.ports.notifications import (
    DeliveryRecord,
    NotificationParameters,
    NotificationParametersSource,
    NotificationStore,
    NotificationUnitOfWorkFactory,
)
from alert_hub.application.use_cases.notification_jobs import DigestTask, SendTask
from alert_hub.application.use_cases.notification_target import (
    DeliveryTarget,
    Dispatch,
    NotificationContext,
    load_notification_context,
    not_sendable,
    preparation_problem,
)
from alert_hub.application.use_cases.reaction_link_issuer import ReactionLinkIssuer
from alert_hub.domain.alerts.assignment_lifecycle import allowed_reactions
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.address_mask import mask_address
from alert_hub.domain.notifications.addressing import channel_address
from alert_hub.domain.notifications.delivery import DeliveryStatus
from alert_hub.domain.notifications.digest import should_digest
from alert_hub.domain.notifications.message_values import MessageContext, alert_message_values
from alert_hub.domain.notifications.template import TemplatePurpose, render_template

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PreparationDependencies:
    """Порты подготовки: транзакции, каналы по типу, параметры, выпуск ссылок и часы."""

    unit_of_work: NotificationUnitOfWorkFactory
    channels: Mapping[Channel, NotificationChannel]
    parameters: NotificationParametersSource
    links: ReactionLinkIssuer
    clock: Clock


@dataclass(frozen=True, slots=True)
class PreparedSend:
    """Готовая попытка: кому (для журнала) и что отправить."""

    recipient: DeliveryTarget
    dispatch: Dispatch


class PrepareNotification:
    """Готовит попытку отправки или возвращает None, если отправлять не нужно."""

    def __init__(self, dependencies: PreparationDependencies) -> None:
        self._deps = dependencies

    async def execute(self, task: SendTask) -> PreparedSend | None:
        """Ссылка реакции сохраняется и коммитится до отправки: получатель не увидит «мёртвую» ссылку."""
        parameters = await self._deps.parameters.load()
        async with self._deps.unit_of_work() as store:
            context = await load_notification_context(store, task.assignment_id, task.purpose)
            if context is None:
                return None
            if await self._goes_to_digest(store, context, task, parameters):
                run_at = self._deps.clock.now() + parameters.digest.window
                await _postpone_to_digest(store, context, task, run_at)
                await store.commit()
                return None
            prepared = await self._build(store, context, task, parameters)
            await store.commit()
            return prepared

    async def _goes_to_digest(
        self, store: NotificationStore, context: NotificationContext, task: SendTask, parameters: NotificationParameters
    ) -> bool:
        # В сводку уходит только первая попытка основного канала: повтор и резерв — уже «срочная» доставка.
        # Тихое письмо об авто-закрытии (FR-44) — не уведомление об алерте и в сводку не попадает.
        # Кабинет никого не отвлекает и показывает каждый алерт сам: сводка ему не нужна (D-17).
        if (
            task.channel is Channel.CABINET
            or task.attempt > 1
            or task.is_fallback
            or task.purpose is not TemplatePurpose.ALERT
        ):
            return False
        if not context.alert_type.digest_allowed or parameters.digest.threshold <= 0:
            return False  # сводки выключены или тип их не допускает (FR-3, FR-4): журнал не читаем
        since = self._deps.clock.now() - parameters.digest.window
        delivered = await store.deliveries.delivered_to_employee_since(context.employee.id, since)
        return should_digest(parameters.digest, context.alert_type.digest_allowed, delivered)

    async def _build(
        self, store: NotificationStore, context: NotificationContext, task: SendTask, parameters: NotificationParameters
    ) -> PreparedSend:
        address = channel_address(context.employee, task.channel)
        target = context.target(mask_address(address) if address else None, task.purpose)
        sender = self._deps.channels.get(task.channel)
        template = await store.templates.find(context.alert.type_code, task.purpose, task.channel)
        problem = preparation_problem(sender, address, template is not None)
        if problem is not None or sender is None or address is None or template is None:
            return PreparedSend(target, not_sendable(problem))
        is_alert = task.purpose is TemplatePurpose.ALERT
        reaction_url = None
        # Тихое письмо — без ссылки и без кнопок: реагировать на закрытый алерт уже не нужно (FR-44).
        if is_alert and sender.needs_reaction_link:
            reaction_url = await self._deps.links.issue(store, task.assignment_id, parameters.link_ttl)
        message = MessageContext(context.alert, context.alert_type.title, parameters.zone, reaction_url)
        rendered = render_template(template, alert_message_values(message))
        notification = Notification(
            alert_id=context.alert.id,
            assignment_id=task.assignment_id,
            address=address,
            subject=rendered.subject,
            text=rendered.body,
            reaction_url=reaction_url,
            reactions=allowed_reactions(context.assignment.status) if is_alert else (),
        )
        return PreparedSend(target, Dispatch(notification, sender))


async def _postpone_to_digest(
    store: NotificationStore, context: NotificationContext, task: SendTask, run_at: datetime
) -> None:
    record = DeliveryRecord(
        assignment_id=task.assignment_id,
        channel=task.channel,
        attempt=task.attempt,
        status=DeliveryStatus.DIGESTED,
        address_masked=None,
        error=None,
        sent_at=None,
    )
    await store.deliveries.append(record)
    # Одна активная сводка на сотрудника и канал: остальные уведомления окна присоединятся к ней.
    await store.jobs.schedule(DigestTask(context.employee.id, task.channel).to_job(run_at))
    logger.info("notification_postponed_to_digest", employee_id=str(context.employee.id))
