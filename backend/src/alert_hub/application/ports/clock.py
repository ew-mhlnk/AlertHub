"""Порт часов: всё время в системе — UTC (NFR-6). Подменяется в тестах."""

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """Источник текущего времени."""

    def now(self) -> datetime:
        """Текущее время в UTC (tz-aware)."""
        ...
