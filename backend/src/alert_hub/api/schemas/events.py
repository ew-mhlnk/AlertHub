"""HTTP-схемы POST /events (contracts/events.schema.json, EventAccepted)."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class EventSubjectBody(BaseModel):
    """О чём событие: trip — tms_trip_id, unit — unit_id PFT, employee — ID в системе source."""

    kind: Literal["trip", "unit", "employee"]
    id: str = Field(min_length=1, max_length=128)


class EventBody(BaseModel):
    """Событие внешней системы (ТЗ 7.1). Дедупликация по (source, event_id).

    Лишние поля игнорируются, а не дают 400: в events.schema.json они не запрещены (совместимость версий, п. 28).
    """

    event_id: str = Field(min_length=1, max_length=128)
    source: str = Field(pattern=r"^[a-z][a-z0-9_.-]{1,63}$")
    type: str = Field(pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
    occurred_at: AwareDatetime
    subject: EventSubjectBody
    payload: dict[str, object]


class EventAcceptedBody(BaseModel):
    """Ответ 202: duplicate = true — событие уже было принято."""

    event_id: str
    duplicate: bool
