"""Общее состояние заглушки PFT: трекеры и журнал REST-дозапросов (нужен тесту приёмки этапа 1)."""

from dataclasses import dataclass

from pft_mock.simulator import SimulatedUnit, default_units

UNITS: dict[str, SimulatedUnit] = {unit.unit_id: unit for unit in default_units()}


@dataclass(frozen=True)
class TelemetryRequest:
    """Один вызов GET /units/{id}/telemetry: по нему тест видит, что пропуски забраны через REST."""

    unit_id: str
    from_seq: int
    limit: int
    returned_seqs: tuple[int, ...]


TELEMETRY_REQUESTS: list[TelemetryRequest] = []
