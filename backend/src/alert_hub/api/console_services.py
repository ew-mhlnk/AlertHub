"""Сценарии консоли администрирования (сотрудники, каналы, доступ, инструменты webhooks) и их сборка из портов."""

from collections.abc import Mapping
from dataclasses import dataclass

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.console_admin import ConsoleUnitOfWorkFactory
from alert_hub.application.ports.documents import DocumentTypesPort
from alert_hub.application.ports.notification_channel import NotificationChannel
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.use_cases.console_channels import ListChannels, SendTestNotification
from alert_hub.application.use_cases.console_employees import (
    LinkEmployeeIdentity,
    ListEmployees,
    ListPositions,
    SetEmployeeChannels,
    UnlinkEmployeeIdentity,
)
from alert_hub.application.use_cases.console_users import ListConsoleUsers, SetConsoleUserRoles
from alert_hub.application.use_cases.messenger_links import ConsumeMessengerLink, CreateMessengerLink
from alert_hub.application.use_cases.webhook_tools import (
    ListWebhookDeliveries,
    TestWebhookSubscription,
    WebhookTestPorts,
)
from alert_hub.domain.models.enums import Channel


@dataclass(frozen=True, slots=True)
class ConsolePorts:
    """Порты консоли. channels — подключённые каналы (как у воркеров); webhook_test = None — webhooks выключены."""

    unit_of_work: ConsoleUnitOfWorkFactory
    channels: Mapping[Channel, NotificationChannel]
    telegram_bot_username: str | None = None
    webhook_test: WebhookTestPorts | None = None
    document_types: DocumentTypesPort | None = None


@dataclass(frozen=True, slots=True)
class EmployeeServices:
    """Сотрудники."""

    list_employees: ListEmployees
    list_positions: ListPositions
    set_channels: SetEmployeeChannels
    link_identity: LinkEmployeeIdentity
    unlink_identity: UnlinkEmployeeIdentity
    create_link: CreateMessengerLink
    consume_link: ConsumeMessengerLink


@dataclass(frozen=True, slots=True)
class ConsoleServices:
    """Сценарии консоли."""

    employees: EmployeeServices
    list_users: ListConsoleUsers
    set_roles: SetConsoleUserRoles
    list_channels: ListChannels
    test_channel: SendTestNotification
    webhook_deliveries: ListWebhookDeliveries
    test_webhook: TestWebhookSubscription | None = None
    document_types: DocumentTypesPort | None = None
    """Типы документов из TmsBridge (D-23). None — роутер /document-types не подключается."""


def build_console_services(ports: ConsolePorts, tokens: TokenHasher, clock: Clock) -> ConsoleServices:
    """Все сценарии работают в транзакции консоли с записью в AuditLog."""
    unit_of_work = ports.unit_of_work
    employees = EmployeeServices(
        list_employees=ListEmployees(unit_of_work),
        list_positions=ListPositions(unit_of_work),
        set_channels=SetEmployeeChannels(unit_of_work),
        link_identity=LinkEmployeeIdentity(unit_of_work),
        unlink_identity=UnlinkEmployeeIdentity(unit_of_work),
        create_link=CreateMessengerLink(unit_of_work, tokens, clock, ports.telegram_bot_username),
        consume_link=ConsumeMessengerLink(unit_of_work, tokens, clock),
    )
    return ConsoleServices(
        employees=employees,
        list_users=ListConsoleUsers(unit_of_work),
        set_roles=SetConsoleUserRoles(unit_of_work),
        list_channels=ListChannels(unit_of_work, frozenset(ports.channels), clock),
        test_channel=SendTestNotification(unit_of_work, ports.channels, clock),
        webhook_deliveries=ListWebhookDeliveries(unit_of_work),
        test_webhook=None if ports.webhook_test is None else TestWebhookSubscription(ports.webhook_test, clock),
        document_types=ports.document_types,
    )
