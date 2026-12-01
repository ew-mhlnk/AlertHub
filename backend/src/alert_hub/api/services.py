"""Сценарии, которые вызывают роутеры API, и их сборка из портов (этап 3: FR-31…FR-35; AGENTS 4, пп. 10, 17, 21)."""

from dataclasses import dataclass

from alert_hub.api.console_services import ConsolePorts, ConsoleServices, build_console_services
from alert_hub.api.metrics_service import MetricsService
from alert_hub.application.ports.admin import AdminUnitOfWorkFactory, DeadLetterReplayer
from alert_hub.application.ports.alert_queries import AlertQueries
from alert_hub.application.ports.api_clients import ApiClientDirectory
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.console_admin import ConsoleAccess
from alert_hub.application.ports.console_tokens import ConsoleTokenVerifier
from alert_hub.application.ports.directories import DirectorySchemas
from alert_hub.application.ports.external_events import ExternalEventUnitOfWorkFactory
from alert_hub.application.ports.idempotency import IdempotencyStore
from alert_hub.application.ports.liveness import MaintenanceUnitOfWorkFactory
from alert_hub.application.ports.notifications import NotificationUnitOfWorkFactory
from alert_hub.application.ports.rate_limit import ApiParametersSource, RequestCounter
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.ports.webhooks import SecretCipher, WebhookUrlGuard
from alert_hub.application.use_cases.accept_external_event import AcceptExternalEvent
from alert_hub.application.use_cases.authenticate_api_client import AuthenticateApiClient
from alert_hub.application.use_cases.authenticate_console_user import AuthenticateConsoleUser
from alert_hub.application.use_cases.begin_idempotent_request import BeginIdempotentRequest
from alert_hub.application.use_cases.check_trip_documents import CheckTripDocuments
from alert_hub.application.use_cases.close_alert_manually import CloseAlertManually
from alert_hub.application.use_cases.create_api_client import CreateApiClient
from alert_hub.application.use_cases.create_webhook_subscription import CreateWebhookSubscription
from alert_hub.application.use_cases.deactivate_api_client import DeactivateApiClient
from alert_hub.application.use_cases.deactivate_webhook_subscription import DeactivateWebhookSubscription
from alert_hub.application.use_cases.enforce_rate_limit import EnforceRateLimit
from alert_hub.application.use_cases.escalation_assembly import build_escalate_assignment
from alert_hub.application.use_cases.event_unit_maintenance import (
    MAINTENANCE_FINISHED,
    MAINTENANCE_STARTED,
    UnitMaintenanceEvent,
)
from alert_hub.application.use_cases.finish_idempotent_request import FinishIdempotentRequest
from alert_hub.application.use_cases.get_directory import GetDirectory
from alert_hub.application.use_cases.list_alerts import ListAlerts
from alert_hub.application.use_cases.list_api_clients import ListApiClients
from alert_hub.application.use_cases.list_directories import ListDirectories
from alert_hub.application.use_cases.list_dlq_messages import ListDlqMessages
from alert_hub.application.use_cases.list_employee_alerts import ListEmployeeAlerts
from alert_hub.application.use_cases.list_webhook_subscriptions import ListWebhookSubscriptions
from alert_hub.application.use_cases.react_via_api import ReactViaApi
from alert_hub.application.use_cases.react_via_link import ReactViaLink
from alert_hub.application.use_cases.react_via_messenger import ReactViaMessenger
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.record_reaction import RecordReaction
from alert_hub.application.use_cases.replace_directory import ReplaceDirectory
from alert_hub.application.use_cases.resend_notification import ResendNotification
from alert_hub.application.use_cases.resolve_dlq_message import ResolveDlqMessage
from alert_hub.application.use_cases.set_unit_maintenance import SetUnitMaintenance
from alert_hub.application.use_cases.show_alert import ShowAlert
from alert_hub.application.use_cases.show_alert_timeline import ShowAlertTimeline
from alert_hub.application.use_cases.show_reaction_link import ShowReactionLink


@dataclass(frozen=True, slots=True)
class MessengerSecrets:
    """Секреты входящих вызовов мессенджеров. None — интеграция выключена, вызовы отклоняются с 401."""

    telegram_secret_token: str | None
    viber_auth_token: str | None


@dataclass(frozen=True, slots=True)
class ApiPorts:
    """Порты, из которых собираются сценарии API."""

    unit_of_work: NotificationUnitOfWorkFactory
    api_clients: ApiClientDirectory
    tokens: TokenHasher
    clock: Clock
    maintenance_unit_of_work: MaintenanceUnitOfWorkFactory
    alert_queries: AlertQueries
    events_unit_of_work: ExternalEventUnitOfWorkFactory
    check_trip: CheckTripDocuments | None = None
    """Проверка документов (этап 6). None — роутер /checks/trip не подключается (тесты других этапов)."""
    admin: "AdminPorts | None" = None
    """Админ-API (этап 7). None — роутеры /api-clients и /dlq не подключаются."""
    console: ConsolePorts | None = None
    """Консоль администрирования: сотрудники, каналы, доступ. None — её роутеры не подключаются."""


@dataclass(frozen=True, slots=True)
class AdminPorts:
    """Порты админ-API: транзакция с AuditLog и повтор сообщений DLQ."""

    unit_of_work: AdminUnitOfWorkFactory
    replayer: DeadLetterReplayer
    cipher: SecretCipher | None = None
    """Шифрование секретов webhooks. None — ключи не заданы: роутер подписок не подключается."""
    url_guard: WebhookUrlGuard | None = None
    directory_schemas: DirectorySchemas | None = None
    """JSON Schema справочников. None — роутер /directories не подключается."""


@dataclass(frozen=True, slots=True)
class WebhookServices:
    """Сценарии подписок webhooks."""

    list_subscriptions: ListWebhookSubscriptions
    create_subscription: CreateWebhookSubscription
    deactivate_subscription: DeactivateWebhookSubscription


@dataclass(frozen=True, slots=True)
class DirectoryServices:
    """Сценарии справочников (AGENTS 4, п. 22)."""

    list_directories: ListDirectories
    get_directory: GetDirectory
    replace_directory: ReplaceDirectory


@dataclass(frozen=True, slots=True)
class AdminServices:
    """Сценарии админ-API (AGENTS 4, пп. 21, 29)."""

    list_api_clients: ListApiClients
    create_api_client: CreateApiClient
    deactivate_api_client: DeactivateApiClient
    list_dlq_messages: ListDlqMessages
    resolve_dlq_message: ResolveDlqMessage
    webhooks: WebhookServices | None = None
    directories: DirectoryServices | None = None


@dataclass(frozen=True, slots=True)
class ApiGuards:
    """Порты общих механизмов API (этап 7): идемпотентность, лимит частоты, вход консоли.

    console_tokens = None — вход консоли по OIDC не настроен, работают только ключи API.
    """

    idempotency: IdempotencyStore
    request_counter: RequestCounter
    parameters: ApiParametersSource
    console_tokens: ConsoleTokenVerifier | None
    console_access: ConsoleAccess | None = None
    """Роли, выданные в консоли. None — действуют только роли из токена SSO."""


@dataclass(frozen=True, slots=True)
class AlertReads:
    """Сценарии чтения алертов: список, карточка, журнал, «мои алерты»."""

    list_alerts: ListAlerts
    show_alert: ShowAlert
    show_timeline: ShowAlertTimeline
    list_employee_alerts: ListEmployeeAlerts


@dataclass(frozen=True, slots=True)
class ApiServices:
    """Готовые сценарии для роутеров."""

    authenticate: AuthenticateApiClient
    authenticate_console: AuthenticateConsoleUser
    rate_limit: EnforceRateLimit
    begin_idempotent: BeginIdempotentRequest
    finish_idempotent: FinishIdempotentRequest
    react_via_api: ReactViaApi
    show_link: ShowReactionLink
    react_via_link: ReactViaLink
    react_via_messenger: ReactViaMessenger
    close_alert: CloseAlertManually
    messengers: MessengerSecrets
    set_maintenance: SetUnitMaintenance
    resend: ResendNotification
    reads: AlertReads
    accept_event: AcceptExternalEvent
    check_trip: CheckTripDocuments | None = None
    admin: AdminServices | None = None
    metrics: MetricsService | None = None
    """GET /metrics. None — эндпоинт не подключается."""
    console: ConsoleServices | None = None
    """Консоль администрирования. None — её роутеры не подключаются."""


def build_api_services(ports: ApiPorts, messengers: MessengerSecrets, guards: ApiGuards) -> ApiServices:
    """Реакция из любого источника применяется одним общим сценарием RecordReaction (FR-31…FR-35)."""
    journal = RecordAlertEvent(ports.clock)
    record = RecordReaction(journal, build_escalate_assignment(journal, ports.clock), ports.clock)
    return ApiServices(
        authenticate=AuthenticateApiClient(ports.api_clients, ports.tokens),
        authenticate_console=AuthenticateConsoleUser(guards.console_tokens, guards.console_access),
        rate_limit=EnforceRateLimit(guards.request_counter, guards.parameters),
        begin_idempotent=BeginIdempotentRequest(guards.idempotency, ports.clock),
        finish_idempotent=FinishIdempotentRequest(guards.idempotency),
        react_via_api=ReactViaApi(ports.unit_of_work, record),
        show_link=ShowReactionLink(ports.unit_of_work, ports.tokens, ports.clock),
        react_via_link=ReactViaLink(ports.unit_of_work, ports.tokens, record, ports.clock),
        react_via_messenger=ReactViaMessenger(ports.unit_of_work, record),
        close_alert=CloseAlertManually(ports.unit_of_work, journal, ports.clock),
        messengers=messengers,
        set_maintenance=SetUnitMaintenance(ports.maintenance_unit_of_work, ports.clock),
        resend=ResendNotification(ports.unit_of_work, ports.clock),
        check_trip=ports.check_trip,
        reads=_reads(ports.alert_queries),
        accept_event=_accept_event(ports),
        admin=None if ports.admin is None else _admin(ports.admin, ports.tokens),
        console=None if ports.console is None else build_console_services(ports.console, ports.tokens, ports.clock),
    )


def _reads(queries: AlertQueries) -> AlertReads:
    return AlertReads(ListAlerts(queries), ShowAlert(queries), ShowAlertTimeline(queries), ListEmployeeAlerts(queries))


def _accept_event(ports: ApiPorts) -> AcceptExternalEvent:
    # Реестр типов POST /events: новый тип — новый обработчик и строка здесь (принцип 3.3).
    handlers = {
        MAINTENANCE_STARTED: UnitMaintenanceEvent(enabled=True, clock=ports.clock),
        MAINTENANCE_FINISHED: UnitMaintenanceEvent(enabled=False, clock=ports.clock),
    }
    return AcceptExternalEvent(ports.events_unit_of_work, handlers)


def _admin(ports: AdminPorts, tokens: TokenHasher) -> AdminServices:
    return AdminServices(
        list_api_clients=ListApiClients(ports.unit_of_work),
        create_api_client=CreateApiClient(ports.unit_of_work, tokens),
        deactivate_api_client=DeactivateApiClient(ports.unit_of_work),
        list_dlq_messages=ListDlqMessages(ports.unit_of_work),
        resolve_dlq_message=ResolveDlqMessage(ports.unit_of_work, ports.replayer),
        webhooks=_webhooks(ports),
        directories=_directories(ports),
    )


def _directories(ports: AdminPorts) -> DirectoryServices | None:
    if ports.directory_schemas is None:
        return None
    unit_of_work = ports.unit_of_work
    return DirectoryServices(ListDirectories(unit_of_work), GetDirectory(unit_of_work),
                             ReplaceDirectory(unit_of_work, ports.directory_schemas))  # fmt: skip


def _webhooks(ports: AdminPorts) -> WebhookServices | None:
    if ports.cipher is None or ports.url_guard is None:
        return None
    return WebhookServices(
        list_subscriptions=ListWebhookSubscriptions(ports.unit_of_work),
        create_subscription=CreateWebhookSubscription(ports.unit_of_work, ports.cipher, ports.url_guard),
        deactivate_subscription=DeactivateWebhookSubscription(ports.unit_of_work),
    )
