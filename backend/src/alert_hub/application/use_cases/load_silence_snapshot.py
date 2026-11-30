"""Снимок для проверки молчания: трекеры, LastSeen, последние алерты и пороги (FR-8…FR-10; AGENTS 4, п. 25).

LastSeen берётся из PostgreSQL и дополняется горячим кэшем Redis: в PostgreSQL он сбрасывается раз в минуту,
а Redis знает самое свежее. Сбой Redis не мешает проверке — данные из PostgreSQL отстают не больше чем
на период сброса, что много меньше любого порога молчания (AGENTS 4, п. 25: Redis — только кэш).
"""

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta

import structlog

from alert_hub.application.ports.cache import LastSeenCache
from alert_hub.application.ports.liveness import LivenessUnitOfWorkFactory
from alert_hub.domain.liveness.snapshot import LIVENESS_TYPE_CODES, AlertKey, SilenceSnapshot, alert_key
from alert_hub.domain.liveness.thresholds import SilenceLadder
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.unit import LastSeen

logger = structlog.get_logger(__name__)

CLOSED_ALERTS_WINDOW = timedelta(days=30)
"""Насколько назад смотреть закрытые алерты молчания (технический предел выборки, не бизнес-порог).

Закрытый вручную алерт не открывается снова в том же эпизоде молчания; эпизод, который длится дольше
этого окна без единого сообщения, снова даст алерт — это напоминание, а не дубль.
"""


class LoadSilenceSnapshot:
    """Читает всё одной транзакцией только на чтение."""

    def __init__(self, unit_of_work: LivenessUnitOfWorkFactory, cache: LastSeenCache) -> None:
        self._unit_of_work = unit_of_work
        self._cache = cache

    async def execute(self, now: datetime, opening_allowed: bool) -> SilenceSnapshot:
        """Снимок на момент now; opening_allowed — можно ли открывать FR-8/FR-9 (FR-15, пауза)."""
        async with self._unit_of_work() as unit_of_work:
            watch = unit_of_work.silence_watch
            units = tuple(await watch.units(now))
            stored = list(await watch.last_seen())
            alerts = await watch.latest_alerts(LIVENESS_TYPE_CODES, now - CLOSED_ALERTS_WINDOW)
            ladder = SilenceLadder(await watch.thresholds())
        stored.extend(await self._hot_cache())
        return SilenceSnapshot(
            now=now,
            units=units,
            seen=_seen_by_unit(stored),
            latest=_latest_by_key(alerts),
            ladder=ladder,
            opening_allowed=opening_allowed,
        )

    async def _hot_cache(self) -> list[LastSeen]:
        try:
            return list(await self._cache.snapshot())
        except Exception as error:  # Redis — только кэш: проверка идёт по PostgreSQL (AGENTS 4, п. 25)
            logger.warning("last_seen_cache_unavailable", error_type=type(error).__name__)
            return []


def _seen_by_unit(records: Iterable[LastSeen]) -> Mapping[str, Mapping[str, datetime]]:
    # Для каждого трекера и датчика — самое позднее время приёма из PostgreSQL и Redis.
    seen: dict[str, dict[str, datetime]] = {}
    for record in records:
        by_sensor = seen.setdefault(record.unit_id, {})
        known = by_sensor.get(record.sensor)
        if known is None or record.last_received_at > known:
            by_sensor[record.sensor] = record.last_received_at
    return seen


def _latest_by_key(alerts: Iterable[Alert]) -> Mapping[AlertKey, Alert]:
    latest: dict[AlertKey, Alert] = {}
    for alert in alerts:
        if alert.unit_id is None:
            continue
        key = alert_key(alert.type_code, alert.unit_id, alert.sensor)
        known = latest.get(key)
        if known is None or alert.triggered_at > known.triggered_at:
            latest[key] = alert
    return latest
