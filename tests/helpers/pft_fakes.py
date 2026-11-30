"""Подделки PFT для модульных тестов: REST-клиент и горячий кэш LastSeen."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from alert_hub.application.ports.pft import PftUnit, PftUnitState, TelemetryPage
from alert_hub.domain.models.unit import LastSeen


class FakeLastSeenCache:
    """LastSeenCache в памяти; broken=True изображает недоступный Redis."""

    def __init__(self, broken: bool = False) -> None:
        self.records: list[LastSeen] = []
        self.broken = broken

    async def remember_all(self, records: Sequence[LastSeen]) -> None:
        if self.broken:
            raise ConnectionError("redis down")
        self.records.extend(records)

    async def snapshot(self) -> Sequence[LastSeen]:
        return list(self.records)

    async def seen(self, unit_id: str, sensor: str) -> LastSeen | None:
        if self.broken:
            raise ConnectionError("redis down")
        mine = [item for item in self.records if (item.unit_id, item.sensor) == (unit_id, sensor)]
        return max(mine, key=lambda item: item.last_received_at, default=None)


@dataclass
class FakePft:
    """PftClient: заранее заданные ответы и журнал вызовов telemetry_since."""

    units: list[PftUnit] = field(default_factory=list)
    states: list[PftUnitState] = field(default_factory=list)
    pages: dict[int, TelemetryPage] = field(default_factory=dict)
    calls: list[tuple[str, int, int]] = field(default_factory=list)
    error: Exception | None = None

    async def list_units(self) -> Sequence[PftUnit]:
        self._raise_if_broken()
        return self.units

    async def units_state(self) -> Sequence[PftUnitState]:
        self._raise_if_broken()
        return self.states

    async def telemetry_since(self, unit_id: str, from_seq: int, limit: int) -> TelemetryPage:
        self._raise_if_broken()
        self.calls.append((unit_id, from_seq, limit))
        return self.pages.get(from_seq, TelemetryPage(items=[], next_from_seq=None))

    def _raise_if_broken(self) -> None:
        if self.error is not None:
            raise self.error
