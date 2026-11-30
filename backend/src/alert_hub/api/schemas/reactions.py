"""HTTP-схемы реакций, ссылок и ручного закрытия (contracts/openapi.yaml: ReactionRequest, ReactionResult,
ReactionLinkResult, ReactionLinkCard, ReactionLinkReactionRequest, ReasonRequest)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from alert_hub.api.schemas.utc_time import UtcDateTime

ReactionKind = Literal["acknowledged", "in_progress", "resolved", "reassigned", "rejected", "help_requested"]
IdentitySystemName = Literal["tms", "truckoffice", "telegram", "viber", "email"]


class StrictBody(BaseModel):
    """Неизвестные поля в теле запроса — ошибка 400: опечатка интегратора не должна тихо теряться."""

    model_config = ConfigDict(extra="forbid")


class EmployeeRefBody(StrictBody):
    """Сотрудник по ID во внешней системе (7.3)."""

    system: IdentitySystemName
    external_id: str = Field(min_length=1, max_length=128)


class ReactionRequestBody(StrictBody):
    """POST /alerts/{id}/reactions."""

    employee_ref: EmployeeRefBody
    reaction: ReactionKind
    comment: str | None = Field(default=None, max_length=2000)
    reassign_to: EmployeeRefBody | None = None


class LinkReactionBody(StrictBody):
    """POST /reaction-links/{token}/reactions."""

    reaction: ReactionKind
    comment: str | None = Field(default=None, max_length=2000)


class ReasonBody(StrictBody):
    """Причина действия (ручное закрытие)."""

    reason: str = Field(min_length=3, max_length=2000)


class ReactionResultBody(BaseModel):
    """Итог реакции."""

    alert_id: UUID
    assignment_id: UUID
    assignment_status: str
    alert_status: str


class ReactionLinkResultBody(ReactionResultBody):
    """Ответ реакции по ссылке: next_token — одноразовый токен следующего шага (принял → решено) или None."""

    next_token: str | None


class ReactionLinkCardBody(BaseModel):
    """Карточка для страницы /r/{token}: минимум персональных данных (AGENTS 4, п. 17)."""

    alert_type_code: str
    alert_title: str
    severity: str
    tms_trip_id: str | None
    triggered_at: UtcDateTime
    allowed_reactions: list[str]
    expires_at: UtcDateTime
