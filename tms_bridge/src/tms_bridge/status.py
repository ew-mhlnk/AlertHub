"""Состояние копии для /health: ведущая она или в резерве и давно ли прошла последняя сверка."""

import time
from dataclasses import dataclass
from enum import StrEnum

STALE_SYNCS = 5
"""Столько пропущенных сверок подряд — уже авария, а не задержка."""


class Role(StrEnum):
    """Роль копии."""

    STARTING = "starting"
    LEADER = "leader"
    STANDBY = "standby"


@dataclass(slots=True)
class BridgeStatus:
    """Меняет рабочий цикл, читает API. Оба живут в одном event loop, блокировки не нужны."""

    full_sync_sec: float
    role: Role = Role.STARTING
    last_sync: float | None = None

    def synced(self) -> None:
        """Полная сверка прошла успешно."""
        self.last_sync = time.monotonic()

    def failed(self) -> None:
        """Цикл прервался: до новой блокировки копия не ведущая."""
        self.role = Role.STARTING

    @property
    def sync_age_sec(self) -> float | None:
        """Сколько секунд назад была последняя полная сверка этой копии."""
        return None if self.last_sync is None else round(time.monotonic() - self.last_sync, 1)

    @property
    def is_ready(self) -> bool:
        """Резервная копия готова всегда; ведущая — если сверка не отстала."""
        if self.role is Role.STANDBY:
            return True
        age = self.sync_age_sec
        return self.role is Role.LEADER and age is not None and age <= self.full_sync_sec * STALE_SYNCS
