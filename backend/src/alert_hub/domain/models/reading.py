"""Показание датчика в том виде, в каком его видят правила (ТЗ 5.2, FR-12)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class Signal(StrEnum):
    """Что именно измерено. Одно сообщение PFT даёт одно или несколько показаний разных сигналов."""

    TEMPERATURE = "temperature"
    SETPOINT = "setpoint"
    REEFER_MODE = "reefer_mode"
    UNIT_POWER = "unit_power"
    COMPARTMENT_POWER = "compartment_power"
    DOOR = "door"
    PANIC_BUTTON = "panic_button"
    CARGO_ALARM = "cargo_alarm"


@dataclass(frozen=True, slots=True)
class Reading:
    """Одно показание: числовое (температура, setpoint) или состояние (дверь open/closed, режим).

    Правила работают по recorded_at — времени на устройстве (FR-12). lat/lon — координаты из конверта
    сообщения (могут быть пустыми), по ним FR-2 проверяет геозону, а Binding — выезд из зоны выгрузки.
    UNIT_POWER приходит только в полном снимке установки (reefer), поэтому по нему видно,
    что сообщение перечисляет все камеры (FR-1c).
    """

    message_id: UUID
    unit_id: str
    signal: Signal
    sensor: str
    recorded_at: datetime
    received_at: datetime
    compartment: int | None = None
    numeric_value: float | None = None
    state_value: str | None = None
    lat: float | None = None
    lon: float | None = None
