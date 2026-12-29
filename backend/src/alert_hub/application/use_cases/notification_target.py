"""Загрузка всего, что нужно для уведомления назначению: алерт, тип, сотрудник (FR-50…FR-53).

Отдельный модуль, потому что этим пользуются и отправка одного уведомления, и сводка.
"""

from dataclasses import dataclass
from uuid import UUID

import structlog

from alert_hub.application.ports.notification_channel import DeliveryResult, Notification, NotificationChannel
from alert_hub.application.ports.notifications import NotificationStore
from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.assignment_lifecycle import TERMINAL_STATUSES
from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES
from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus
from alert_hub.domain.notifications.template import TemplatePurpose

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DeliveryTarget:
    """Кому и о чём была попытка: этого хватает, чтобы записать журнал и решить, что дальше (FR-51, FR-52)."""

    alert_id: UUID
    employee_id: UUID
    address_masked: str | None
    fallback_channel: Channel | None
    urgent: bool = False
    """Срочный тип: доставки в кабинет мало, резервный канал всё равно нужен (D-17)."""


@dataclass(frozen=True, slots=True)
class NotificationContext:
    """Назначение, его алерт, тип алерта и сотрудник."""

    assignment: AlertAssignment
    alert: Alert
    alert_type: AlertType
    employee: Employee

    def target(self, address_masked: str | None, purpose: TemplatePurpose = TemplatePurpose.ALERT) -> DeliveryTarget:
        """Получатель попытки для журнала доставки. У тихого письма резервного канала нет (FR-44: только email)."""
        fallback = self.assignment.fallback_channel if purpose is TemplatePurpose.ALERT else None
        return DeliveryTarget(self.alert.id, self.employee.id, address_masked, fallback, self.alert_type.urgent)


@dataclass(frozen=True, slots=True)
class Dispatch:
    """Что и через какой канал отправить. ready_result заполнен, если отправлять нечем (нет канала, адреса, шаблона)."""

    notification: Notification | None = None
    sender: NotificationChannel | None = None
    ready_result: DeliveryResult | None = None

    async def deliver(self) -> DeliveryResult:
        """Отправляет через канал или сразу возвращает постоянную ошибку подготовки (повторять бессмысленно)."""
        if self.ready_result is not None or self.sender is None or self.notification is None:
            return self.ready_result or DeliveryResult(DeliveryStatus.PERMANENT_FAILURE, "not_prepared")
        return await self.sender.send(self.notification)


def preparation_problem(sender: NotificationChannel | None, address: str | None, has_template: bool) -> str | None:
    """Почему отправить нельзя: канал не настроен, у сотрудника нет адреса или нет шаблона (FR-53)."""
    if sender is None:
        return "channel_not_configured"
    if address is None:
        return "no_address"
    if not has_template:
        return "no_template"
    return None


def not_sendable(problem: str | None) -> Dispatch:
    """Попытка без вызова канала: результат — постоянная ошибка с причиной."""
    return Dispatch(ready_result=DeliveryResult(DeliveryStatus.PERMANENT_FAILURE, problem or "not_prepared"))


async def load_notification_context(
    store: NotificationStore, assignment_id: UUID, purpose: TemplatePurpose = TemplatePurpose.ALERT
) -> NotificationContext | None:
    """None — уведомлять не нужно: алерт закрыт, получатель уже ответил или данные удалены.

    Тихое письмо об авто-закрытии (FR-44) как раз про закрытый алерт и уходит любому ответственному.
    """
    assignment = await store.assignments.get_assignment(assignment_id)
    alert = None if assignment is None else await store.alerts.get(assignment.alert_id)
    if assignment is None or alert is None:
        return None
    if purpose is TemplatePurpose.ALERT and not _still_awaited(assignment, alert):
        return None
    alert_type = await store.alert_types.get(alert.type_code)
    employee = await store.employees.get(assignment.employee_id)
    if alert_type is None or employee is None:
        logger.error("notification_context_incomplete", alert_id=str(alert.id))
        return None
    return NotificationContext(assignment, alert, alert_type, employee)


def _still_awaited(assignment: AlertAssignment, alert: Alert) -> bool:
    if assignment.status in TERMINAL_STATUSES:
        return False
    if alert.status in CLOSED_ALERT_STATUSES:
        logger.info("notification_skipped_alert_closed", alert_id=str(alert.id))
        return False
    return True
