"""Сборка обработчиков webhooks для воркера (ТЗ 7.2; AGENTS 4, п. 28).

Рассылка события по подпискам работает всегда. Отправка подписчику требует ключей шифрования секретов
(ALERTHUB_WEBHOOK_KEYS): без них задача отправки падает с понятной ошибкой и видна в scheduled_jobs.
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from alert_hub.adapters.channels.webhook import HttpxWebhookSender
from alert_hub.adapters.security.secret_cipher import AesGcmSecretCipher
from alert_hub.adapters.security.webhook_url_guard import DnsWebhookUrlGuard
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, JobKind, NewJob
from alert_hub.application.use_cases.deliver_webhook import DeliverWebhook, WebhookDeliveryPorts
from alert_hub.application.use_cases.fan_out_webhook_event import FanOutWebhookEvent, WebhookFanOutStore
from alert_hub.application.use_cases.run_due_jobs import JobHandler, handler_key
from alert_hub.application.use_cases.webhook_jobs import DELIVERY_SCOPE, FANOUT_SCOPE
from alert_hub.config_api import WebhookSettings


class WebhooksNotConfiguredError(Exception):
    """Воркер запущен без ALERTHUB_WEBHOOK_KEYS, а подписки уже есть."""


class DisabledWebhookDelivery:
    """Отправка без ключей шифрования: ошибка вместо тихого пропуска (задача уйдёт в failed после попыток)."""

    periodic = False

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Всегда ошибка конфигурации."""
        raise WebhooksNotConfiguredError("Не заданы ALERTHUB_WEBHOOK_KEYS: секрет подписи не расшифровать")


@dataclass(frozen=True, slots=True)
class WebhookHandlers:
    """Обработчики и закрытие HTTP-клиента при остановке."""

    handlers: Mapping[str, JobHandler]
    close: Callable[[], Awaitable[None]]


async def _nothing_to_close() -> None:
    return None


def build_webhook_handlers(unit_of_work: Callable[[], WebhookFanOutStore], clock: Clock) -> WebhookHandlers:
    """Обработчики send_webhook: рассылка и отправка."""
    fan_out: JobHandler = FanOutWebhookEvent(unit_of_work, clock)
    settings = WebhookSettings.from_environment()
    if settings is None:
        handlers = {handler_key(JobKind.SEND_WEBHOOK, FANOUT_SCOPE): fan_out,
                    handler_key(JobKind.SEND_WEBHOOK, DELIVERY_SCOPE): _disabled()}  # fmt: skip
        return WebhookHandlers(handlers, _nothing_to_close)
    sender = HttpxWebhookSender(settings.timeout_sec)
    ports = WebhookDeliveryPorts(unit_of_work, AesGcmSecretCipher(settings.keys),
                                 DnsWebhookUrlGuard(settings.allow_private_networks), sender)  # fmt: skip
    handlers = {handler_key(JobKind.SEND_WEBHOOK, FANOUT_SCOPE): fan_out,
                handler_key(JobKind.SEND_WEBHOOK, DELIVERY_SCOPE): _deliver(ports, clock)}  # fmt: skip
    return WebhookHandlers(handlers, sender.close)


def _disabled() -> JobHandler:
    return DisabledWebhookDelivery()


def _deliver(ports: WebhookDeliveryPorts, clock: Clock) -> JobHandler:
    return DeliverWebhook(ports, clock)
