"""Запись журнала алерта AlertTimeline: только добавление (ТЗ 6.2; AGENTS 3, п. 12)."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class ActorType(StrEnum):
    """Кто совершил действие: система, клиент API или пользователь консоли (AGENTS 4, п. 21)."""

    SYSTEM = "system"
    API_CLIENT = "api_client"
    USER = "user"


@dataclass(frozen=True, slots=True)
class Actor:
    """Автор действия для журнала и AuditLog: тип и id (клиент API, пользователь консоли или система)."""

    type: ActorType
    id: str | None = None


SYSTEM_ACTOR = Actor(ActorType.SYSTEM)


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    """Неизменяемое событие алерта. details — короткие пары «ключ — значение» без персональных данных."""

    id: UUID
    alert_id: UUID
    event: str
    recorded_at: datetime
    actor_type: ActorType = ActorType.SYSTEM
    actor_id: str | None = None
    details: tuple[tuple[str, str], ...] = field(default_factory=tuple)
