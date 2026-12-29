"""HTTP-схемы консоли администрирования: сотрудники, пользователи консоли, каналы, отправки webhooks."""

from collections.abc import Sequence
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from alert_hub.api.pagination import encode_cursor
from alert_hub.api.schemas.list_queries import SortedPageQuery
from alert_hub.api.schemas.reactions import StrictBody
from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.ports.console_admin import (
    ConsoleUserRecord,
    EmployeeQuery,
    EmployeeSort,
    TmsPosition,
    WebhookDeliveryRecord,
    WebhookDeliverySort,
)
from alert_hub.application.ports.pages import Page
from alert_hub.application.use_cases.console_channels import ChannelState
from alert_hub.domain.identity.console_roles import ConsoleRole
from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.models.enums import Channel, IdentitySystem

MAX_IDS = 200


class WebhookDeliveryListQuery(SortedPageQuery):
    """Страница и сортировка отправок webhook."""

    sort: WebhookDeliverySort | None = None


class EmployeeListQuery(SortedPageQuery):
    """q — часть ФИО, почты или телефона; ids — точный список ID через запятую."""

    sort: EmployeeSort | None = None
    q: str | None = Field(default=None, max_length=128)
    ids: str | None = Field(default=None, max_length=MAX_IDS * 37)

    @field_validator("ids")
    @classmethod
    def _uuids(cls, raw: str | None) -> str | None:
        for item in (raw or "").split(","):
            if item.strip():
                UUID(item.strip())
        return raw

    def query(self) -> EmployeeQuery:
        """Запрос для сценария."""
        ids = tuple(UUID(item.strip()) for item in (self.ids or "").split(",") if item.strip())
        return EmployeeQuery(self.q.strip() if self.q and self.q.strip() else None, ids, self.page())


class IdentityBody(BaseModel):
    """ID сотрудника во внешней системе."""

    system: IdentitySystem
    external_id: str


class EmployeeBody(BaseModel):
    """Сотрудник для консоли. Персональные данные видят только роли консоли с доступом к настройкам."""

    id: UUID
    full_name: str | None
    email: str | None
    phone: str | None
    active: bool
    identities: list[IdentityBody]
    muted_channels: list[Channel]


class PositionBody(BaseModel):
    """Должность TMS и сколько сотрудников на ней работает."""

    code: str
    title: str | None
    employees: int


class PositionListBody(BaseModel):
    """Должности для выбора в роли."""

    items: list[PositionBody]


class EmployeePageBody(BaseModel):
    """Страница сотрудников."""

    items: list[EmployeeBody]
    next_cursor: str | None


class EmployeeChannelsBody(StrictBody):
    """Каналы, по которым сотруднику не слать, и причина."""

    muted_channels: list[Channel] = Field(max_length=len(Channel))
    reason: str = Field(min_length=3, max_length=2000)


class IdentityLinkBody(StrictBody):
    """Привязка ID во внешней системе."""

    system: IdentitySystem
    external_id: str = Field(min_length=1, max_length=256)


class MessengerLinkRequestBody(StrictBody):
    """Для какого мессенджера ссылка (пока только Telegram)."""

    system: IdentitySystem = IdentitySystem.TELEGRAM


class MessengerLinkBody(BaseModel):
    """Ссылка для сотрудника."""

    url: str
    expires_at: UtcDateTime


class ConsoleProfileBody(BaseModel):
    """Кто вошёл и с какими ролями (выданными в консоли или из SSO)."""

    subject: str
    name: str | None
    roles: list[ConsoleRole]


class ConsoleUserBody(BaseModel):
    """Пользователь консоли."""

    subject: str
    display_name: str | None
    roles: list[ConsoleRole]
    last_seen_at: UtcDateTime | None
    updated_by: str | None
    roles_updated_at: UtcDateTime | None


class ConsoleUserListBody(BaseModel):
    """Все пользователи консоли."""

    items: list[ConsoleUserBody]


class ConsoleUserRolesBody(StrictBody):
    """Новые роли (пусто — доступа нет), имя для списка и причина."""

    roles: list[ConsoleRole] = Field(max_length=len(ConsoleRole))
    display_name: str | None = Field(default=None, max_length=256)
    reason: str = Field(min_length=3, max_length=2000)


class ChannelStatusBody(BaseModel):
    """Канал: подключён ли на сервере и доставка за 24 часа."""

    channel: Channel
    configured: bool
    delivered_24h: int
    failed_24h: int
    last_error: str | None
    last_error_at: UtcDateTime | None


class ChannelListBody(BaseModel):
    """Все каналы."""

    items: list[ChannelStatusBody]


class ChannelTestBody(StrictBody):
    """Кому отправить тестовое сообщение."""

    employee_id: UUID


class TestResultBody(BaseModel):
    """Итог тестовой отправки."""

    delivered: bool
    status_code: int | None = None
    error: str | None = None


class WebhookDeliveryBody(BaseModel):
    """Отправка события подписчику: pending/running — ещё идёт, done — доставлено, failed — попытки кончились."""

    id: UUID
    event_type: str | None
    attempts: int
    status: str
    last_error: str | None
    created_at: UtcDateTime
    updated_at: UtcDateTime


class WebhookDeliveryPageBody(BaseModel):
    """Страница отправок."""

    items: list[WebhookDeliveryBody]
    next_cursor: str | None


def employee_body(employee: Employee) -> EmployeeBody:
    """Ответ Employee."""
    identities = [IdentityBody(system=item.system, external_id=item.external_id) for item in employee.identities]
    return EmployeeBody(id=employee.id, full_name=employee.full_name, email=employee.email, phone=employee.phone,
                        active=employee.active, identities=identities,
                        muted_channels=sorted(employee.muted_channels))  # fmt: skip


def employee_page(page: Page[Employee]) -> EmployeePageBody:
    """Ответ EmployeePage."""
    return EmployeePageBody(
        items=[employee_body(item) for item in page.items], next_cursor=encode_cursor(page.next_cursor)
    )


def console_user_body(user: ConsoleUserRecord) -> ConsoleUserBody:
    """Ответ ConsoleUser."""
    return ConsoleUserBody(subject=user.subject, display_name=user.display_name, roles=sorted(user.roles),
                           last_seen_at=user.last_seen_at, updated_by=user.updated_by,
                           roles_updated_at=user.roles_updated_at)  # fmt: skip


def channel_body(state: ChannelState) -> ChannelStatusBody:
    """Ответ ChannelStatus."""
    stats = state.stats
    return ChannelStatusBody(channel=state.channel, configured=state.configured, delivered_24h=stats.delivered,
                             failed_24h=stats.failed, last_error=stats.last_error,
                             last_error_at=stats.last_error_at)  # fmt: skip


def webhook_delivery_page(page: Page[WebhookDeliveryRecord]) -> WebhookDeliveryPageBody:
    """Ответ WebhookDeliveryPage."""
    items = [WebhookDeliveryBody(id=item.id, event_type=item.event_type, attempts=item.attempts, status=item.status,
                                 last_error=item.last_error, created_at=item.created_at, updated_at=item.updated_at)
             for item in page.items]  # fmt: skip
    return WebhookDeliveryPageBody(items=items, next_cursor=encode_cursor(page.next_cursor))


def position_list(positions: Sequence[TmsPosition]) -> PositionListBody:
    """Должности в порядке названий."""
    return PositionListBody(
        items=[PositionBody(code=item.code, title=item.title, employees=item.employees) for item in positions]
    )
