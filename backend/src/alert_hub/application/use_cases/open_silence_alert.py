"""Открыть алерт «трекер молчит» (FR-8) или «датчик молчит» (FR-9) с получателями первой ступени.

Получатели и задачи отправки создаёт OpenAlert по матрице recipient_rules в той же транзакции (FR-30;
AGENTS 3, п. 10). Ступень 0 запоминается, чтобы лестница порогов не подключила её второй раз.
"""

from collections.abc import Mapping

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import LivenessStore
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.domain.alerts.dedup import DedupValues, render_dedup_key
from alert_hub.domain.alerts.factory import NewAlert
from alert_hub.domain.liveness.snapshot import FR_8, FR_9, SilenceOpening
from alert_hub.domain.liveness.thresholds import SilenceSubject
from alert_hub.domain.models.alert import CriteriaSnapshot

logger = structlog.get_logger(__name__)

TYPE_BY_SUBJECT: Mapping[SilenceSubject, str] = {SilenceSubject.TRACKER: FR_8, SilenceSubject.SENSOR: FR_9}
"""Что молчит → тип алерта: трекер — FR-8, датчик — FR-9 (ТЗ 4.1)."""


class OpenSilenceAlert:
    """Создаёт алерт молчания, если по ключу ещё нет открытого (повторный запуск ничего не дублирует)."""

    def __init__(self, opener: OpenAlert, clock: Clock) -> None:
        self._opener = opener
        self._clock = clock

    async def execute(self, store: LivenessStore, opening: SilenceOpening) -> bool:
        """True — алерт создан; False — тип выключен в справочнике или открытый алерт уже есть."""
        type_code = TYPE_BY_SUBJECT[opening.subject]
        alert_type = (await store.alert_types.load_active()).get(type_code)
        if alert_type is None:
            logger.warning("silence_alert_type_inactive", type_code=type_code)
            return False
        unit = opening.unit
        values = DedupValues(type_code, trip_id=unit.tms_trip_id, unit_id=unit.unit_id, sensor=opening.sensor)
        dedup_key = render_dedup_key(alert_type.dedup_template, values)
        if await store.alerts.find_open_by_dedup_key(dedup_key) is not None:
            return False
        new_alert = NewAlert(
            alert_type=alert_type,
            dedup_key=dedup_key,
            triggered_at=self._clock.now(),
            directory_revision=await store.alert_types.revision(),
            trip_id=unit.trip_id,
            unit_id=unit.unit_id,
            sensor=opening.sensor,
            criteria_snapshot=CriteriaSnapshot(tms_trip_id=unit.tms_trip_id),
        )
        alert = await self._opener.execute(store, new_alert, _details(opening))
        await store.liveness_levels.save(alert.id, opening.threshold.level, unit.context)
        return True


def _details(opening: SilenceOpening) -> tuple[tuple[str, str], ...]:
    threshold = opening.threshold
    return (
        ("context", threshold.context.value),
        ("silent_since", opening.silent_since.isoformat()),
        ("threshold_sec", str(int(threshold.silence.total_seconds()))),
        ("level", str(threshold.level)),
    )
