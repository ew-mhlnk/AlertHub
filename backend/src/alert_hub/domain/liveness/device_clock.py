"""Проверка времени на устройстве: можно ли верить recorded_at (FR-10, FR-12; AGENTS 4, п. 18)."""

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, slots=True)
class DeviceClockPolicy:
    """Пороги из справочника parameters (FR-11).

    future_tolerance — насколько recorded_at может быть позже received_at (по умолчанию 300 с).
    history_limit — срок хранения телеметрии PFT (5.1, п. 7): более старое время на устройстве считается неверным.
    """

    future_tolerance: timedelta
    history_limit: timedelta


def is_device_clock_valid(recorded_at: datetime, received_at: datetime, policy: DeviceClockPolicy) -> bool:
    """True, если recorded_at правдоподобно.

    Неверное время не повод выбросить показание: оно сохраняется, но правила по нему не запускаются,
    а по трекеру открывается FR-10 (AGENTS 4, п. 18). Сравниваем с received_at, а не с часами Alert Hub,
    потому что дозапрошенные через REST сообщения законно приходят спустя часы.
    """
    if recorded_at - received_at > policy.future_tolerance:
        return False
    return received_at - recorded_at <= policy.history_limit
