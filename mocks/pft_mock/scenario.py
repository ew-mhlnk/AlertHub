"""Сценарий приёмки этапа 1 (ТЗ 9): N сообщений, часть специально пропущена, часть отправлена дважды.

Все N сообщений лежат в истории трекера (их отдаёт REST-дозапрос), а в брокер уходят только непропущенные.
Сообщение с seq 1 никогда не пропускается: первое сообщение задаёт точку отсчёта seq у Alert Hub.
Последнее сообщение пропускается всегда: такой «хвост» не виден по seq и находится только сверкой 5.4.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import uuid4

from pft_mock import messages
from pft_mock.simulator import SimulatedUnit

Message = tuple[str, dict[str, object]]


@dataclass(frozen=True)
class AcceptanceSettings:
    """Сколько сообщений отправить, сколько пропустить и сколько продублировать; seed — для повторяемости."""

    count: int = 1000
    skip: int = 20
    duplicate: int = 10
    seed: int = 1


@dataclass(frozen=True)
class AcceptancePlan:
    """Что сделала заглушка: все сообщения, пропущенные и продублированные seq, порядок публикации."""

    unit: SimulatedUnit
    all_messages: list[Message]
    skipped_seqs: list[int]
    duplicated_seqs: list[int]
    publish_order: list[Message]


def build_acceptance_plan(settings: AcceptanceSettings, started_at: datetime) -> AcceptancePlan:
    """Создаёт новый трекер, его историю и порядок публикации в брокер."""
    if settings.count < 3 or settings.skip + 1 > settings.count or settings.duplicate > settings.count - settings.skip:
        raise ValueError("Нужно count >= 3, skip < count и duplicate <= count - skip")
    rng = random.Random(settings.seed)
    unit = SimulatedUnit(f"PFT-ACC-{uuid4().hex[:8]}", "ТЕСТ-0001", messages.Position(53.9, 27.56), auto_publish=False)
    first_recorded_at = started_at - timedelta(seconds=settings.count)
    all_messages = [
        _message(unit, seq, first_recorded_at + timedelta(seconds=seq), rng) for seq in range(1, settings.count + 1)
    ]
    for routing_key, body in all_messages:
        unit.record(routing_key, body)
    skipped = sorted([settings.count, *rng.sample(range(2, settings.count), settings.skip - 1)])
    published = [item for item in all_messages if _seq(item) not in set(skipped)]
    duplicated = sorted(_seq(item) for item in rng.sample(published, settings.duplicate))
    return AcceptancePlan(unit, all_messages, skipped, duplicated, _with_duplicates(published, duplicated, rng))


def _with_duplicates(published: list[Message], duplicated: list[int], rng: random.Random) -> list[Message]:
    # Копия уходит позже оригинала, как при повторной публикации после потерянного подтверждения (5.1, п. 1).
    order = list(published)
    for seq in duplicated:
        original_index = next(index for index, item in enumerate(order) if _seq(item) == seq)
        order.insert(rng.randint(original_index + 1, len(order)), order[original_index])
    return order


def _message(unit: SimulatedUnit, seq: int, recorded_at: datetime, rng: random.Random) -> Message:
    base = messages.envelope(unit.unit_id, seq, recorded_at, unit.position)
    if seq % 50 == 0:
        state = "open" if seq % 100 == 0 else "closed"
        return "telemetry.event.door", messages.door(base, state, "closed" if state == "open" else "open")
    if seq % 25 == 0:
        return "telemetry.reading.reefer", messages.reefer(base, "continuous", {1: 4, 2: -18})
    values = {1: 4.0 + rng.uniform(-0.8, 0.8), 2: -18.0 + rng.uniform(-0.8, 0.8)}
    return "telemetry.reading.temperature", messages.temperature(base, values)


def _seq(item: Message) -> int:
    return int(str(item[1]["seq"]))
