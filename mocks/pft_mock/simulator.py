"""Состояние трекеров заглушки: сквозной seq и история сообщений для REST-дозапроса (5.1, п. 3)."""

import random
from dataclasses import dataclass, field
from datetime import datetime

from pft_mock import messages


@dataclass
class SimulatedUnit:
    """Один трекер: номер, координаты и история отправленных сообщений."""

    unit_id: str
    plate: str
    position: messages.Position
    last_seq: int = 0
    auto_publish: bool = True
    history: list[tuple[str, dict[str, object]]] = field(default_factory=list)

    def next_temperature(self, recorded_at: datetime) -> tuple[str, dict[str, object]]:
        """Следующее показание температуры двух камер около +4 °C и −18 °C."""
        self.last_seq += 1
        base = messages.envelope(self.unit_id, self.last_seq, recorded_at, self.position)
        values = {1: 4.0 + random.uniform(-0.8, 0.8), 2: -18.0 + random.uniform(-0.8, 0.8)}
        item = ("telemetry.reading.temperature", messages.temperature(base, values))
        self.history.append(item)
        return item

    def record(self, routing_key: str, message: dict[str, object]) -> None:
        """Кладёт готовое сообщение в историю — как PFT, который сначала пишет к себе, потом публикует (5.1)."""
        self.last_seq = max(self.last_seq, _seq_of(message))
        self.history.append((routing_key, message))

    def messages_from(self, from_seq: int, limit: int) -> list[tuple[str, dict[str, object]]]:
        """Сообщения с seq >= from_seq, как отдаёт GET /units/{id}/telemetry."""
        selected = [item for item in self.history if _seq_of(item[1]) >= from_seq]
        return selected[:limit]


def _seq_of(message: dict[str, object]) -> int:
    seq = message["seq"]
    if not isinstance(seq, int):
        raise TypeError("seq должен быть целым")
    return seq


def default_units() -> list[SimulatedUnit]:
    """Два трекера на прицепах, совпадают с рейсом из tms_mock."""
    return [
        SimulatedUnit("PFT-1001", "АА1234-7", messages.Position(53.9006, 27.5590)),
        SimulatedUnit("PFT-1002", "АВ5678-7", messages.Position(52.4345, 30.9754)),
    ]
