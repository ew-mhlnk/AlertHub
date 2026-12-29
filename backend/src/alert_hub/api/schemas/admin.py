"""HTTP-схемы админ-API: ApiClient*, Dlq* (contracts/openapi.yaml)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from alert_hub.api.pagination import encode_cursor
from alert_hub.api.schemas.reactions import StrictBody
from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.ports.admin import ApiClientRecord, DlqRecord, DlqStatus, NewApiClient
from alert_hub.application.ports.pages import Page
from alert_hub.domain.models.enums import IdentitySystem

ApiClientScope = Literal[
    "events:write", "checks:write", "alerts:read", "alerts:read:own", "alerts:read:all", "alerts:close",
    "reactions:write", "webhooks:manage", "directories:manage", "units:manage", "ops:manage", "api_clients:manage",
]  # fmt: skip
PREVIEW_BYTES = 200
PERSONAL_DATA_SOURCES = ("tms",)
"""В событиях TMS есть ФИО и табельные номера: начало тела для них не показываем (AGENTS 3, п. 11)."""


class ApiClientCreateBody(StrictBody):
    """Новый клиент API."""

    name: str = Field(min_length=2, max_length=128)
    scopes: list[ApiClientScope] = Field(min_length=1)
    identity_system: IdentitySystem | None = None

    def to_new(self) -> NewApiClient:
        """Данные для сценария."""
        return NewApiClient(self.name, frozenset(self.scopes), self.identity_system)


class ApiClientBody(BaseModel):
    """Клиент API без ключа."""

    id: UUID
    name: str
    scopes: list[str]
    identity_system: IdentitySystem | None
    active: bool
    created_at: UtcDateTime


class ApiClientCreatedBody(ApiClientBody):
    """Клиент и ключ, который показывается один раз."""

    api_key: str


class ApiClientPageBody(BaseModel):
    """Страница клиентов."""

    items: list[ApiClientBody]
    next_cursor: str | None


class DlqMessageBody(BaseModel):
    """Сообщение DLQ. payload_preview — начало тела, если в нём не может быть персональных данных."""

    id: UUID
    source: str
    routing_key: str
    message_id: str | None
    error: str
    payload_preview: str | None
    received_at: UtcDateTime
    status: DlqStatus


class DlqPageBody(BaseModel):
    """Страница DLQ."""

    items: list[DlqMessageBody]
    next_cursor: str | None


def api_client_body(client: ApiClientRecord) -> ApiClientBody:
    """Ответ ApiClient."""
    return ApiClientBody(id=client.id, name=client.name, scopes=sorted(client.scopes),
                         identity_system=client.identity_system, active=client.active,
                         created_at=client.created_at)  # fmt: skip


def api_client_page(page: Page[ApiClientRecord]) -> ApiClientPageBody:
    """Ответ ApiClientPage."""
    return ApiClientPageBody(items=[api_client_body(item) for item in page.items],
                             next_cursor=encode_cursor(page.next_cursor))  # fmt: skip


def dlq_message_body(record: DlqRecord) -> DlqMessageBody:
    """Ответ DlqMessage."""
    return DlqMessageBody(id=record.id, source=record.source, routing_key=record.routing_key,
                          message_id=record.message_id, error=record.error, payload_preview=_preview(record),
                          received_at=record.received_at, status=record.status)  # fmt: skip


def dlq_page(page: Page[DlqRecord]) -> DlqPageBody:
    """Ответ DlqPage."""
    return DlqPageBody(items=[dlq_message_body(item) for item in page.items],
                       next_cursor=encode_cursor(page.next_cursor))  # fmt: skip


def _preview(record: DlqRecord) -> str | None:
    if any(source in record.source for source in PERSONAL_DATA_SOURCES):
        return None
    return record.body[:PREVIEW_BYTES].decode("utf-8", errors="replace")
