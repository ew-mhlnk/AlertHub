"""Какие записи LastSeen обновляет сообщение трекера (ТЗ 6.1, FR-8, FR-9; AGENTS 4, п. 3)."""

from alert_hub.domain.models.telemetry import TelemetryKind, TelemetryMessage
from alert_hub.domain.models.unit import LastSeen

TRACKER_SENSOR = "tracker"
"""Запись «трекер на связи» (FR-8): обновляется любым корректным сообщением трекера."""

_KINDS_WITHOUT_OWN_SENSOR: frozenset[TelemetryKind] = frozenset(
    {
        TelemetryKind.REEFER,
        TelemetryKind.REEFER_CHANGE,
        TelemetryKind.POSITION,
        TelemetryKind.PANIC_BUTTON,
        TelemetryKind.CARGO_ALARM,
    }
)
"""У этих сообщений нет ID датчика в payload: молчание отслеживаем по типу сообщения."""


def is_physical_sensor(name: str) -> bool:
    """True — запись LastSeen относится к датчику из payload (температура, дверь), а не к трекеру или типу сообщения.

    Именно такие датчики контролирует FR-9: «нет данных от датчика температуры/двери дольше порога».
    """
    if name == TRACKER_SENSOR:
        return False
    return name not in {kind.value for kind in _KINDS_WITHOUT_OWN_SENSOR}


def seen_sensors(message: TelemetryMessage) -> tuple[LastSeen, ...]:
    """Записи LastSeen, которые нужно обновить по этому сообщению.

    Отказ датчика (sensor_fault) не обновляет сам датчик: сообщение «датчик сломан» не значит,
    что датчик присылает данные (FR-9). Но трекер при этом на связи (FR-8).
    """
    names = [TRACKER_SENSOR]
    if message.kind in _KINDS_WITHOUT_OWN_SENSOR:
        names.append(message.kind.value)
    if message.kind is not TelemetryKind.SENSOR_FAULT:
        names.extend(message.sensors)
    return tuple(
        LastSeen(
            unit_id=message.unit_id,
            sensor=name,
            last_recorded_at=message.recorded_at,
            last_received_at=message.received_at,
        )
        for name in dict.fromkeys(names)
    )
