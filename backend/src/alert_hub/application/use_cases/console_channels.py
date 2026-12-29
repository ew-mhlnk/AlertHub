"""Каналы доставки в консоли: какие подключены на сервере, как работают за сутки, и тестовая отправка (FR-50…FR-52).

Токены ботов и пароли почты задаются только в окружении сервера (NFR-9): консоль их не показывает и не меняет,
а лишь сообщает, подключён ли канал.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.console_admin import (
    ChannelNotConfiguredError,
    ChannelStats,
    ConsoleUnitOfWorkFactory,
    EmployeeNotFoundError,
)
from alert_hub.application.ports.notification_channel import DeliveryResult, Notification, NotificationChannel
from alert_hub.domain.journal.timeline import Actor
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.addressing import channel_address
from alert_hub.domain.notifications.delivery import DeliveryStatus

logger = structlog.get_logger(__name__)

STATS_WINDOW = timedelta(hours=24)
WITHOUT_CARD = frozenset({Channel.WEBHOOK, Channel.CABINET})
"""У webhooks свой раздел, а личный кабинет (D-17) подключать и проверять незачем: он есть всегда."""
TEST_TEXT = "Проверка связи Alert Hub: это тестовое сообщение, отвечать на него не нужно."


@dataclass(frozen=True, slots=True)
class ChannelState:
    """Канал: подключён ли на сервере и статистика доставки за сутки."""

    channel: Channel
    configured: bool
    stats: ChannelStats


class ListChannels:
    """Состояние каналов, которые подключают на сервере."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory, configured: frozenset[Channel], clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._configured = configured
        self._clock = clock

    async def execute(self) -> Sequence[ChannelState]:
        """Каналы в постоянном порядке."""
        async with self._unit_of_work() as store:
            stats = await store.delivery_reports.channel_stats(self._clock.now() - STATS_WINDOW)
        by_channel = {item.channel: item for item in stats}
        channels = [channel for channel in Channel if channel not in WITHOUT_CARD]
        empty = {channel: ChannelStats(channel, 0, 0, None, None) for channel in channels}
        return [ChannelState(channel, channel in self._configured, by_channel.get(channel, empty[channel]))
                for channel in channels]  # fmt: skip


class SendTestNotification:
    """Отправляет сотруднику тестовое сообщение по каналу сразу, без очереди и без записи в журнал алерта."""

    def __init__(
        self, unit_of_work: ConsoleUnitOfWorkFactory, channels: Mapping[Channel, NotificationChannel], clock: Clock
    ) -> None:
        self._unit_of_work = unit_of_work
        self._channels = channels
        self._clock = clock

    async def execute(self, channel: Channel, employee_id: UUID, actor: Actor) -> DeliveryResult:
        """Ошибки: ChannelNotConfiguredError (409), EmployeeNotFoundError (404). Нет адреса — результат с ошибкой."""
        sender = self._channels.get(channel)
        if sender is None:
            raise ChannelNotConfiguredError("Канал не подключён на сервере")
        async with self._unit_of_work() as store:
            employee = await store.employee_admin.get(employee_id)
            if employee is None:
                raise EmployeeNotFoundError("Сотрудник не найден")
            await store.audit.append(AuditRecord(actor, "channel.test_sent", "employee", str(employee_id),
                                                 details=(("channel", channel.value),)))  # fmt: skip
            await store.commit()
        address = channel_address(employee, channel)
        if address is None:
            return DeliveryResult(DeliveryStatus.PERMANENT_FAILURE, "У сотрудника нет адреса в этом канале")
        result = await sender.send(_test_message(address, self._clock.now()))
        logger.info("channel_test_sent", channel=channel.value, status=result.status.value)
        return result


def _test_message(address: str, now: datetime) -> Notification:
    marker = uuid4()
    return Notification(alert_id=marker, assignment_id=marker, address=address, subject="Alert Hub: проверка связи",
                        text=f"{TEST_TEXT}\n{now:%d.%m.%Y %H:%M} UTC")  # fmt: skip
