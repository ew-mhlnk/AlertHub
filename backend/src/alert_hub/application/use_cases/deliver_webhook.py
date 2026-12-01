"""Отправка webhook одному подписчику с подписью HMAC (ТЗ 7.2; AGENTS 4, п. 28; 9.4).

Подпись: X-AlertHub-Signature: t=<unix>,v1=<hex hmac-sha256(секрет, t + "." + body)>. Получатель отбрасывает
запросы старше 5 минут и дубли по event_id. Не 2xx или сбой сети — исключение: задачу повторит исполнитель
scheduled_jobs с растущей паузой (FR-51). Отключённой подписке ничего не отправляется.
"""

import hashlib
import hmac
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, NewJob
from alert_hub.application.ports.unit_of_work import UnitOfWork
from alert_hub.application.ports.webhooks import (
    SecretCipher,
    WebhookDeliveryError,
    WebhookSender,
    WebhookSubscriptions,
    WebhookUrlGuard,
)
from alert_hub.application.use_cases.webhook_jobs import WebhookDeliveryTask

logger = structlog.get_logger(__name__)

SIGNATURE_HEADER = "X-AlertHub-Signature"
EVENT_ID_HEADER = "X-AlertHub-Event-Id"


class WebhookSecretsStore(UnitOfWork, Protocol):
    """Чтение подписки и её секрета."""

    @property
    def webhooks(self) -> WebhookSubscriptions:
        """Подписки."""
        ...


@dataclass(frozen=True, slots=True)
class WebhookDeliveryPorts:
    """Порты отправки."""

    unit_of_work: Callable[[], WebhookSecretsStore]
    cipher: SecretCipher
    guard: WebhookUrlGuard
    sender: WebhookSender


def sign(secret: str, timestamp: int, body: bytes) -> str:
    """Значение заголовка подписи (получатель проверяет его через hmac.compare_digest)."""
    digest = hmac.new(secret.encode(), str(timestamp).encode() + b"." + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


class DeliverWebhook:
    """Обработчик задачи send_webhook со scope webhook_delivery."""

    periodic = False

    def __init__(self, ports: WebhookDeliveryPorts, clock: Clock) -> None:
        self._ports = ports
        self._clock = clock

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Одна попытка отправки. Ошибка — исключение и повтор позже."""
        task = WebhookDeliveryTask.from_job(job)
        async with self._ports.unit_of_work() as store:
            found = await store.webhooks.secret_of(task.subscription_id)
        if found is None or not found[0].active:
            logger.info("webhook_skipped_inactive", subscription_id=str(task.subscription_id))
            return None
        subscription, encrypted = found
        await self._ports.guard.check(subscription.url)
        body = task.body.encode()
        headers = {
            "Content-Type": "application/json",
            SIGNATURE_HEADER: sign(self._ports.cipher.decrypt(encrypted), int(self._clock.now().timestamp()), body),
            EVENT_ID_HEADER: str(task.event_id),
        }
        status = await self._ports.sender.post(subscription.url, body, headers)
        logger.info("webhook_attempt", subscription_id=str(subscription.id), attempt=job.attempt, status=status)
        if not 200 <= status < 300:
            raise WebhookDeliveryError(f"Подписчик ответил {status}")
        return None
