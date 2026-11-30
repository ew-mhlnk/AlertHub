"""Открытие FR-8/FR-9 перепроверяет LastSeen: трекер мог выйти на связь уже после снимка (гонка снимка и открытия)."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from alert_hub.application.use_cases.open_silence_alert import OpenSilenceAlert
from alert_hub.domain.liveness.snapshot import FR_8, FR_9, SilenceOpening, UnitWatch
from alert_hub.domain.liveness.thresholds import SilenceSubject, SilenceThreshold, TripContext
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.models.unit import LastSeen
from helpers.ingestion_fakes import FixedClock
from helpers.pft_fakes import FakeLastSeenCache
from helpers.rules_builders import alert_type, settings

NOW = FixedClock().now()
SILENT_SINCE = NOW - timedelta(hours=2)
THRESHOLD = SilenceThreshold(SilenceSubject.TRACKER, TripContext.OFF_TRIP, 0, timedelta(hours=1), RecipientRole.TECH)


class _Opener:
    """Вместо OpenAlert: запоминает, что алерт открыли бы."""

    def __init__(self) -> None:
        self.opened: list[Any] = []

    async def execute(self, store: object, new_alert: Any, details: object) -> Any:
        self.opened.append(new_alert)
        return SimpleNamespace(id=new_alert.dedup_key)


class _Levels:
    async def save(self, alert_id: object, level: int, context: object) -> None:
        return None


class _AlertTypes:
    async def load_active(self) -> dict[str, Any]:
        return {code: alert_type(code, settings(), dedup_template=f"{code}:{{unit_id}}") for code in (FR_8, FR_9)}

    async def revision(self) -> int:
        return 1


class _Alerts:
    async def find_open_by_dedup_key(self, dedup_key: str) -> None:
        return None


def _store() -> Any:
    return SimpleNamespace(alert_types=_AlertTypes(), alerts=_Alerts(), liveness_levels=_Levels())


def _opening(sensor: str | None = None) -> SilenceOpening:
    unit = UnitWatch(unit_id="U-1", monitoring_since=NOW - timedelta(days=10))
    subject = SilenceSubject.SENSOR if sensor else SilenceSubject.TRACKER
    return SilenceOpening(subject, unit, THRESHOLD, SILENT_SINCE, sensor)


def _seen(sensor: str, received_at: datetime) -> LastSeen:
    return LastSeen("U-1", sensor, received_at, received_at)


async def _open(cache: FakeLastSeenCache, sensor: str | None = None) -> list[Any]:
    opener = _Opener()
    use_case = OpenSilenceAlert(opener, FixedClock(), cache)  # type: ignore[arg-type]
    await use_case.execute(_store(), _opening(sensor))
    return opener.opened


async def test_tracker_spoke_after_snapshot_no_alert() -> None:
    cache = FakeLastSeenCache()
    cache.records.append(_seen("tracker", NOW - timedelta(milliseconds=5)))
    assert await _open(cache) == []


async def test_sensor_spoke_after_snapshot_no_alert() -> None:
    cache = FakeLastSeenCache()
    cache.records.append(_seen("temp-1", NOW - timedelta(seconds=1)))
    assert await _open(cache, sensor="temp-1") == []


async def test_same_data_as_snapshot_opens_alert() -> None:
    cache = FakeLastSeenCache()
    cache.records.append(_seen("tracker", SILENT_SINCE))  # граница: ничего нового
    [alert] = await _open(cache)
    assert alert.triggered_at == NOW


async def test_never_seen_tracker_opens_alert() -> None:
    assert len(await _open(FakeLastSeenCache())) == 1


async def test_redis_down_decides_by_snapshot() -> None:
    assert len(await _open(FakeLastSeenCache(broken=True))) == 1
