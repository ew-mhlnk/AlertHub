"""Показание датчика в том виде, в каком его видят правила (ТЗ 5.2, FR-12)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Reading:
    """Одно показание: числовое (температура, setpoint) или состояние (дверь open/closed, режим).

    Правила работают по recorded_at — времени на устройстве (FR-12).
    """

    message_id: UUID
    unit_id: str
    sensor: str
    recorded_at: datetime
    received_at: datetime
    compartment: int | None = None
    numeric_value: float | None = None
    state_value: str | None = None
