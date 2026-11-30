"""Показания одного сообщения PFT → правила (ТЗ 5.3: «C → R: обработать seq»; этап 2).

Вызывается внутри транзакции приёма: показания, ход задания и алерты коммитятся вместе с
ProcessedMessage, и сообщение подтверждается только после этого (NFR-1).
"""

from alert_hub.application.ports.rules_store import RulesStore
from alert_hub.application.use_cases.evaluate_rules import EvaluateRules, ReadingBatch
from alert_hub.application.use_cases.track_leg_progress import PositionFix, TrackLegProgress
from alert_hub.domain.models.telemetry import TelemetryMessage
from alert_hub.domain.models.trip import GeoPoint


class RunRulesForMessage:
    """Сохраняет показания, обновляет ход задания и прогоняет правила по сигналам сообщения."""

    def __init__(self, evaluate_rules: EvaluateRules, track_leg_progress: TrackLegProgress) -> None:
        self._evaluate_rules = evaluate_rules
        self._track_leg_progress = track_leg_progress

    async def execute(self, store: RulesStore, message: TelemetryMessage) -> None:
        """Сообщение уже проверено: дубль отсечён, время устройства верное (AGENTS 4, п. 18)."""
        if message.readings:
            await store.readings.add_all(message.readings)
        if message.lat is not None and message.lon is not None:
            fix = PositionFix(message.unit_id, GeoPoint(lat=message.lat, lon=message.lon), message.recorded_at)
            await self._track_leg_progress.execute(store.trips, fix)
        if not message.readings:
            return
        batch = ReadingBatch(
            unit_id=message.unit_id,
            recorded_at=message.recorded_at,
            message_ids=frozenset({message.message_id}),
            signals=frozenset(reading.signal for reading in message.readings),
        )
        await self._evaluate_rules.execute(store, batch)
