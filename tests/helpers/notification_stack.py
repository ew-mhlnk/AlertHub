"""Сценарии этапа 3 поверх подделок: алерт с получателями, очередь канала, реакции — собраны как в воркере и API."""

from dataclasses import dataclass, field, replace
from uuid import UUID, uuid4

from alert_hub.api.services import ApiGuards, ApiPorts, ApiServices, MessengerSecrets, build_api_services
from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.application.ports.notification_channel import DeliveryResult, Notification
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs
from alert_hub.domain.alerts.factory import NewAlert
from alert_hub.domain.alerts.statuses import ClosingPolicy
from alert_hub.domain.models.alert import Alert, AlertAssignment
from alert_hub.domain.models.enums import Channel, IdentitySystem, RecipientRole
from alert_hub.domain.notifications.delivery import DeliveryStatus
from alert_hub.domain.notifications.recipient_rule import RecipientRule
from alert_hub.domain.notifications.template import MessageTemplate, TemplatePurpose
from alert_hub.workers.notification_wiring import NotificationParts, build_notification_handlers
from helpers.alert_queries_stub import EmptyAlertQueries
from helpers.api_guards import memory_guards
from helpers.ingestion_fakes import NOW, FixedClock, InMemoryIngestion
from helpers.notification_fakes import FakeTokenHasher, FixedNotificationParameters, InMemoryNotifications
from helpers.rules_builders import alert_type as build_alert_type
from helpers.rules_builders import settings

URL_BASE = "https://console.test/r/"
TEST_TYPE = "FR-2"
DELIVERED = DeliveryResult(DeliveryStatus.DELIVERED)
TEMPORARY = DeliveryResult(DeliveryStatus.TEMPORARY_FAILURE, "http_503")
PERMANENT = DeliveryResult(DeliveryStatus.PERMANENT_FAILURE, "http_400")


class FakeChannel:
    """Канал доставки: запоминает уведомления и отвечает заранее заданными итогами (по умолчанию — доставлено)."""

    def __init__(self, channel: Channel, needs_reaction_link: bool) -> None:
        self.channel = channel
        self.needs_reaction_link = needs_reaction_link
        self.sent: list[Notification] = []
        self.results: list[DeliveryResult] = []

    async def send(self, notification: Notification) -> DeliveryResult:
        self.sent.append(notification)
        return self.results.pop(0) if self.results else DELIVERED


def _channels() -> dict[Channel, FakeChannel]:
    return {
        Channel.MAIL: FakeChannel(Channel.MAIL, needs_reaction_link=True),
        Channel.TELEGRAM: FakeChannel(Channel.TELEGRAM, needs_reaction_link=False),
        Channel.VIBER: FakeChannel(Channel.VIBER, needs_reaction_link=False),
        Channel.TRUCKOFFICE: FakeChannel(Channel.TRUCKOFFICE, needs_reaction_link=False),
        Channel.CABINET: FakeChannel(Channel.CABINET, needs_reaction_link=False),
    }


def _templates() -> dict[tuple[TemplatePurpose, Channel], MessageTemplate]:
    templates = {}
    for channel in Channel:
        templates[(TemplatePurpose.ALERT, channel)] = MessageTemplate("{alert_title}", "{alert_title}: {reaction_url}")
        templates[(TemplatePurpose.DIGEST, channel)] = MessageTemplate("Сводка", "{alert_count}\n{alert_lines}")
    return templates


@dataclass
class NotificationScene:
    """Хранилище, каналы и сценарии одного теста."""

    store: InMemoryIngestion = field(default_factory=InMemoryIngestion)
    channels: dict[Channel, FakeChannel] = field(default_factory=_channels)
    parameters: FixedNotificationParameters = field(default_factory=FixedNotificationParameters)
    tokens: FakeTokenHasher = field(default_factory=FakeTokenHasher)
    api_clients: dict[str, ApiClient] = field(default_factory=dict)
    guards: ApiGuards = field(default_factory=memory_guards)
    notifications: InMemoryNotifications = field(init=False)

    def __post_init__(self) -> None:
        self.notifications = self.store.notifications
        self.notifications.templates.update(_templates())

    def parts(self) -> NotificationParts:
        return NotificationParts(self.store.unit_of_work, self.channels, self.parameters, self.tokens, FixedClock(),
                                 URL_BASE)  # fmt: skip

    async def run_channel(self, channel: Channel) -> int:
        """Выполняет наступившие задачи очереди канала, как воркер уведомлений (FR-50)."""
        handlers = build_notification_handlers(self.parts())
        runner = RunDueJobs(self.store.unit_of_work, handlers, FixedClock(), {"channel": channel.value})
        return await runner.execute(50)

    def services(self, telegram: str | None = "tg-secret", viber: str | None = "viber-token") -> ApiServices:
        """Сценарии API; telegram и viber — секреты вебхуков (None — интеграция выключена)."""
        unit_of_work = self.store.unit_of_work
        ports = ApiPorts(unit_of_work, ApiClientsInMemory(self.api_clients), self.tokens, FixedClock(), unit_of_work,
                         EmptyAlertQueries(), unit_of_work)  # fmt: skip
        return build_api_services(ports, MessengerSecrets(telegram, viber), self.guards)

    def recipients(self, role: RecipientRole, *names: str, **identities: str) -> list[UUID]:
        """Сотрудники роли (каждому email name@example.test и, если задан, ID мессенджера с суффиксом имени)."""
        ids = []
        for name in names:
            links = [(IdentitySystem(system), f"{value}-{name}") for system, value in identities.items()]
            ids.append(self.notifications.add_employee(name, *links, email=f"{name}@example.test"))
        self.notifications.role_members[role] = ids
        return ids

    def rule(self, *channels: Channel, fallback: Channel | None = None, required: bool = True) -> None:
        """Матрица тестового типа: уровень 0, роль dispatcher."""
        rule = RecipientRule(TEST_TYPE, 0, RecipientRole.DISPATCHER, 900, required, channels, fallback)
        self.notifications.rules[TEST_TYPE] = [rule]

    async def open_alert(
        self, policy: ClosingPolicy = ClosingPolicy.ALL_REQUIRED, digest: bool = True, urgent: bool = False
    ) -> Alert:
        """Новый алерт тестового типа с назначениями и задачами отправки."""
        kind = build_alert_type(TEST_TYPE, settings(), closing_policy=policy, digest_allowed=digest, urgent=urgent)
        self.store.rules.alert_types[TEST_TYPE] = kind
        clock = FixedClock()
        journal = RecordAlertEvent(clock)
        new_alert = NewAlert(kind, f"{TEST_TYPE}:{uuid4()}", clock.now(), 1, unit_id="U-1")
        async with self.store.unit_of_work() as store:
            alert = await OpenAlert(clock, AssignRecipients(clock), journal).execute(store, new_alert, ())
            await store.commit()
        return alert

    def alert(self, alert_id: UUID) -> Alert:
        return next(item for item in self.store.rules.alerts if item.id == alert_id)

    def assignments(self, alert_id: UUID) -> list[AlertAssignment]:
        return self.notifications.assignments_of(alert_id)

    def events(self, alert_id: UUID) -> list[str]:
        return self.store.rules.events_of(self.alert(alert_id))

    def pending_jobs(self) -> list[dict[str, str]]:
        """Ждущие задачи отправки (send_notification). Таймеры эскалации — pending_timers()."""
        return [dict(item.job.arguments) for item in self.store.jobs
                if item.status == "pending" and item.job.kind is JobKind.SEND_NOTIFICATION]  # fmt: skip

    def pending_timers(self) -> list[dict[str, str]]:
        """Ждущие таймеры SLA (scheduled_jobs.kind = escalation, FR-40)."""
        return [dict(item.job.arguments) for item in self.store.jobs
                if item.status == "pending" and item.job.kind is JobKind.ESCALATION]  # fmt: skip

    def make_due(self) -> None:
        """Время повторов и сводок пришло: все ждущие задачи становятся наступившими."""
        for item in self.store.jobs:
            if item.status == "pending":
                item.job = replace(item.job, run_at=NOW)

    def api_client(self, name: str, *scopes: str, system: IdentitySystem | None = None) -> str:
        """Регистрирует активного клиента API и возвращает его ключ."""
        key = f"key-{name}"
        self.api_clients[self.tokens.hash(key)] = ApiClient(uuid4(), name, frozenset(scopes), system)
        return key


class ApiClientsInMemory:
    """Справочник клиентов API по хэшу ключа."""

    def __init__(self, clients: dict[str, ApiClient]) -> None:
        self.clients = clients

    async def find_active_by_key_hash(self, key_hash: str) -> ApiClient | None:
        return self.clients.get(key_hash)
