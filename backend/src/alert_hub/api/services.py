"""Сценарии, которые вызывают роутеры API, и их сборка из портов (этап 3: FR-31…FR-35; AGENTS 4, пп. 10, 17, 21)."""

from dataclasses import dataclass

from alert_hub.application.ports.api_clients import ApiClientDirectory
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import MaintenanceUnitOfWorkFactory
from alert_hub.application.ports.notifications import NotificationUnitOfWorkFactory
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.use_cases.authenticate_api_client import AuthenticateApiClient
from alert_hub.application.use_cases.check_trip_documents import CheckTripDocuments
from alert_hub.application.use_cases.close_alert_manually import CloseAlertManually
from alert_hub.application.use_cases.escalation_assembly import build_escalate_assignment
from alert_hub.application.use_cases.react_via_api import ReactViaApi
from alert_hub.application.use_cases.react_via_link import ReactViaLink
from alert_hub.application.use_cases.react_via_messenger import ReactViaMessenger
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.record_reaction import RecordReaction
from alert_hub.application.use_cases.set_unit_maintenance import SetUnitMaintenance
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
    check_trip: CheckTripDocuments | None = None
    """Проверка документов (этап 6). None — роутер /checks/trip не подключается (тесты других этапов)."""


@dataclass(frozen=True, slots=True)
class ApiServices:
    """Готовые сценарии для роутеров."""

    authenticate: AuthenticateApiClient
    react_via_api: ReactViaApi
    show_link: ShowReactionLink
    react_via_link: ReactViaLink
    react_via_messenger: ReactViaMessenger
    close_alert: CloseAlertManually
    messengers: MessengerSecrets
    set_maintenance: SetUnitMaintenance
    check_trip: CheckTripDocuments | None = None


def build_api_services(ports: ApiPorts, messengers: MessengerSecrets) -> ApiServices:
    """Реакция из любого источника применяется одним общим сценарием RecordReaction (FR-31…FR-35)."""
    journal = RecordAlertEvent(ports.clock)
    record = RecordReaction(journal, build_escalate_assignment(journal, ports.clock), ports.clock)
    return ApiServices(
        authenticate=AuthenticateApiClient(ports.api_clients, ports.tokens),
        react_via_api=ReactViaApi(ports.unit_of_work, record),
        show_link=ShowReactionLink(ports.unit_of_work, ports.tokens, ports.clock),
        react_via_link=ReactViaLink(ports.unit_of_work, ports.tokens, record, ports.clock),
        react_via_messenger=ReactViaMessenger(ports.unit_of_work, record),
        close_alert=CloseAlertManually(ports.unit_of_work, journal, ports.clock),
        messengers=messengers,
        set_maintenance=SetUnitMaintenance(ports.maintenance_unit_of_work, ports.clock),
        check_trip=ports.check_trip,
    )
