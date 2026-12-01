"""Инструменты разработчика для webhooks: журнал отправок подписки и тестовый запрос (ТЗ 7.2; AGENTS 4, п. 28).

Тестовый запрос — событие event_type = "ping" с пустыми data и настоящей подписью: по нему получатель проверяет,
что адрес доступен и подпись сходится. В журнал алертов и в повторы он не попадает.
"""

import json
from dataclasses import dataclass
from uuid import UUID, uuid4

import structlog

from alert_hub.application.ports.admin import AdminUnitOfWorkFactory
from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.console_admin import ConsoleUnitOfWorkFactory, WebhookDeliveryRecord
from alert_hub.application.ports.pages import Page, PageRequest
from alert_hub.application.ports.webhooks import (
    SecretCipher,
    UnsafeWebhookUrlError,
    WebhookSender,
    WebhookSubscriptionNotFoundError,
    WebhookUrlGuard,
)
from alert_hub.application.use_cases.deliver_webhook import EVENT_ID_HEADER, SIGNATURE_HEADER, sign
from alert_hub.domain.journal.timeline import Actor

logger = structlog.get_logger(__name__)

TEST_HEADER = "X-AlertHub-Test"


@dataclass(frozen=True, slots=True)
class WebhookTestResult:
    """Ответ подписчика: HTTP-статус или ошибка соединения."""

    delivered: bool
    status_code: int | None
    error: str | None


class ListWebhookDeliveries:
    """Отправки по подписке, новые первыми."""

    def __init__(self, unit_of_work: ConsoleUnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    async def execute(self, subscription_id: UUID, page: PageRequest) -> Page[WebhookDeliveryRecord]:
        """Страница отправок."""
        async with self._unit_of_work() as store:
            return await store.delivery_reports.webhook_deliveries(subscription_id, page)


@dataclass(frozen=True, slots=True)
class WebhookTestPorts:
    """Что нужно для тестового запроса."""

    unit_of_work: AdminUnitOfWorkFactory
    cipher: SecretCipher
    guard: WebhookUrlGuard
    sender: WebhookSender


class TestWebhookSubscription:
    """Отправляет подписчику подписанный ping и возвращает его ответ."""

    def __init__(self, ports: WebhookTestPorts, clock: Clock) -> None:
        self._ports = ports
        self._clock = clock

    async def execute(self, subscription_id: UUID, actor: Actor) -> WebhookTestResult:
        """Ошибка: WebhookSubscriptionNotFoundError (404)."""
        async with self._ports.unit_of_work() as store:
            found = await store.webhooks.secret_of(subscription_id)
            if found is None or not found[0].active:
                raise WebhookSubscriptionNotFoundError("Подписка не найдена или удалена")
            await store.audit.append(
                AuditRecord(actor, "webhook.test_sent", "webhook_subscription", str(subscription_id))
            )
            await store.commit()
        subscription, encrypted = found
        now = self._clock.now()
        event_id = uuid4()
        body = json.dumps({"event_id": str(event_id), "event_type": "ping", "schema_version": "1.0",
                           "occurred_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": {}}).encode()  # fmt: skip
        signature = sign(self._ports.cipher.decrypt(encrypted), int(now.timestamp()), body)
        headers = {"Content-Type": "application/json", EVENT_ID_HEADER: str(event_id), TEST_HEADER: "1",
                   SIGNATURE_HEADER: signature}  # fmt: skip
        return await self._send(subscription.url, body, headers)

    async def _send(self, url: str, body: bytes, headers: dict[str, str]) -> WebhookTestResult:
        try:
            await self._ports.guard.check(url)
            status = await self._ports.sender.post(url, body, headers)
        except UnsafeWebhookUrlError as error:
            return WebhookTestResult(False, None, f"Адрес запрещён: {error}")
        except Exception as error:
            logger.info("webhook_test_failed", error=type(error).__name__)
            return WebhookTestResult(False, None, f"Не удалось соединиться: {type(error).__name__}")
        return WebhookTestResult(200 <= status < 300, status, None if 200 <= status < 300 else f"Ответ {status}")
