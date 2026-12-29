"""HTTP-схема ResponseDeadline: срок ответа, который идёт по алерту сейчас (contracts/openapi.yaml; FR-40)."""

from pydantic import BaseModel

from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.domain.alerts.response_deadline import ResponseDeadline


class ResponseDeadlineBody(BaseModel):
    """Уровень, чей ответ ждём, срок и сколько всего давалось времени."""

    level: int
    due_at: UtcDateTime
    sla_sec: int


def response_deadline(deadline: ResponseDeadline | None) -> ResponseDeadlineBody | None:
    """Ответ ResponseDeadline; None — ждать некого."""
    if deadline is None:
        return None
    return ResponseDeadlineBody(level=deadline.level, due_at=deadline.due_at, sla_sec=deadline.sla_sec)
