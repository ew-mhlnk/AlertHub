"""Решения по трекеру: молчание (FR-8) и закрытие алерта о неверном времени устройства (FR-10)."""

from datetime import datetime

from alert_hub.domain.liveness.seen_sensors import TRACKER_SENSOR
from alert_hub.domain.liveness.snapshot import (
    FR_8,
    FR_10,
    SilenceLevelUp,
    SilenceOpening,
    SilencePlan,
    SilenceResolution,
    SilenceSnapshot,
    UnitWatch,
    alert_key,
    is_open,
    silent_since,
)
from alert_hub.domain.liveness.thresholds import SilenceSubject
from alert_hub.domain.models.alert import Alert

DATA_RECEIVED = "data_received"
"""Причина авто-закрытия: от трекера или датчика снова пришли данные (FR-8, FR-9: «при появлении данных»)."""
VALID_CLOCK_DATA = "valid_clock_data"
"""Причина авто-закрытия FR-10: пришло показание с правдоподобным временем устройства."""


def tracker_seen_at(snapshot: SilenceSnapshot, unit_id: str) -> datetime | None:
    """Когда трекер последний раз выходил на связь (любое сообщение с верным временем устройства)."""
    return snapshot.seen.get(unit_id, {}).get(TRACKER_SENSOR)


def plan_tracker(snapshot: SilenceSnapshot, unit: UnitWatch, plan: SilencePlan) -> None:
    """FR-8: открыть, поднять ступень или закрыть алерт «трекер молчит»."""
    latest = snapshot.latest.get(alert_key(FR_8, unit.unit_id))
    seen_at = tracker_seen_at(snapshot, unit.unit_id)
    since = silent_since(seen_at, unit.monitoring_since)
    if latest is not None and is_open(latest):
        _follow_open(snapshot, unit, latest, plan)
        return
    if not snapshot.opening_allowed:
        return
    threshold = snapshot.ladder.first(SilenceSubject.TRACKER, unit.context)
    if threshold is None or snapshot.now - since < threshold.silence:
        return
    # Этот эпизод молчания уже давал алерт (например, его закрыли вручную): второй раз не открываем,
    # пока трекер не выйдет на связь и не замолчит снова.
    if latest is not None and latest.triggered_at >= since:
        return
    plan.openings.append(SilenceOpening(SilenceSubject.TRACKER, unit, threshold, since))


def _follow_open(snapshot: SilenceSnapshot, unit: UnitWatch, alert: Alert, plan: SilencePlan) -> None:
    seen_at = tracker_seen_at(snapshot, unit.unit_id)
    if seen_at is not None and seen_at > alert.triggered_at:
        plan.resolutions.append(SilenceResolution(alert, DATA_RECEIVED))
        return
    silence = snapshot.now - silent_since(seen_at, unit.monitoring_since)
    reached = snapshot.ladder.reached(SilenceSubject.TRACKER, unit.context, silence)
    if reached is not None and reached.level > 0:
        plan.level_ups.append(SilenceLevelUp(alert, unit, reached))


def plan_clock(snapshot: SilenceSnapshot, unit: UnitWatch, plan: SilencePlan) -> None:
    """FR-10 закрывается, когда после открытия пришло показание с верным временем.

    LastSeen сдвигают только такие показания (AGENTS 4, п. 18), поэтому свежий LastSeen трекера и есть признак.
    """
    alert = snapshot.latest.get(alert_key(FR_10, unit.unit_id))
    if alert is None or not is_open(alert):
        return
    seen_at = tracker_seen_at(snapshot, unit.unit_id)
    if seen_at is not None and seen_at > alert.triggered_at:
        plan.resolutions.append(SilenceResolution(alert, VALID_CLOCK_DATA))
