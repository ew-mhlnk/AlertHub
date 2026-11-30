"""Входящее сообщение трекера PFT после проверки по контракту (ТЗ 5.2; AGENTS 4, пп. 3, 18, 19)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from alert_hub.domain.models.reading import Reading


class TelemetryKind(StrEnum):
    """Тип сообщения трекера — последняя часть routing key (5.2)."""

    TEMPERATURE = "temperature"
    REEFER = "reefer"
    POSITION = "position"
    REEFER_CHANGE = "reefer_change"
    DOOR = "door"
    PANIC_BUTTON = "panic_button"
    CARGO_ALARM = "cargo_alarm"
    SENSOR_FAULT = "sensor_fault"


@dataclass(frozen=True, slots=True)
class TelemetryMessage:
    """Конверт сообщения трекера и датчики, которые в нём отчитались.

    sensors — ID датчиков из payload (температурные датчики камер, датчик двери). Для сообщений без
    своего датчика (установка, координаты, кнопка) список пуст, контроль молчания их учитывает по типу.
    lat / lon — координаты из конверта (могут быть пустыми). readings — показания для правил (этап 2).
    """

    message_id: UUID
    unit_id: str
    seq: int
    recorded_at: datetime
    received_at: datetime
    kind: TelemetryKind
    sensors: tuple[str, ...]
    lat: float | None = None
    lon: float | None = None
    readings: tuple[Reading, ...] = ()


@dataclass(frozen=True, slots=True)
class SeqRange:
    """Непрерывный диапазон пропущенных seq, включая обе границы (5.3)."""

    first_seq: int
    last_seq: int

    @property
    def size(self) -> int:
        """Сколько сообщений в диапазоне."""
        return self.last_seq - self.first_seq + 1
