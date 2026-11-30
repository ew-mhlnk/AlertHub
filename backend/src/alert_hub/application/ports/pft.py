"""Порт REST API PFT: реестр трекеров, сверка seq, дозапрос пропусков (ТЗ 5.1 п. 6, 5.3, 5.4)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from alert_hub.application.ports.telemetry import RawTelemetry


@dataclass(frozen=True, slots=True)
class PftUnit:
    """Трекер из реестра PFT (GET /units)."""

    unit_id: str
    plate: str | None


@dataclass(frozen=True, slots=True)
class PftUnitState:
    """Последний seq трекера в PFT (GET /units/state)."""

    unit_id: str
    last_seq: int
    last_recorded_at: datetime | None


@dataclass(frozen=True, slots=True)
class TelemetryPage:
    """Страница дозапроса. next_from_seq = None — данные кончились.

    Элементы — сырые сообщения с origin = REST: Ingestion проверяет их так же, как сообщения из брокера.
    """

    items: Sequence[RawTelemetry]
    next_from_seq: int | None


class PftUnavailableError(Exception):
    """PFT не ответил или ответил ошибкой: задача повторяется позже с паузой (AGENTS 9.3)."""


class PftClient(Protocol):
    """REST-клиент PFT. Таймауты и пул соединений — обязательны (AGENTS 9.3)."""

    async def list_units(self) -> Sequence[PftUnit]:
        """GET /units."""
        ...

    async def units_state(self) -> Sequence[PftUnitState]:
        """GET /units/state."""
        ...

    async def telemetry_since(self, unit_id: str, from_seq: int, limit: int) -> TelemetryPage:
        """GET /units/{id}/telemetry?from_seq=&limit=."""
        ...
