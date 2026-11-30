"""Решения по датчикам: «трекер на связи, но датчик температуры/двери молчит дольше порога» (FR-9).

Молчание датчика меряется от времени последних данных трекера, а не от «сейчас»: если замолчал весь трекер,
это FR-8, и FR-9 по его датчикам не растёт.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from alert_hub.domain.liveness.seen_sensors import is_physical_sensor
from alert_hub.domain.liveness.snapshot import (
    FR_9,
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
from alert_hub.domain.liveness.tracker_silence import DATA_RECEIVED, tracker_seen_at
from alert_hub.domain.models.alert import Alert


@dataclass(frozen=True, slots=True)
class SensorView:
    """Датчик трекера и время последних данных: его и трекера в целом."""

    unit: UnitWatch
    sensor: str
    sensor_seen_at: datetime
    tracker_seen_at: datetime | None

    @property
    def silent_since(self) -> datetime:
        """С какого момента датчик молчит (не раньше начала контроля трекера)."""
        return silent_since(self.sensor_seen_at, self.unit.monitoring_since)

    @property
    def gap(self) -> timedelta:
        """Сколько трекер присылал данные без этого датчика."""
        if self.tracker_seen_at is None or self.tracker_seen_at <= self.silent_since:
            return timedelta(0)
        return self.tracker_seen_at - self.silent_since


def sensors_of(snapshot: SilenceSnapshot, unit: UnitWatch) -> list[SensorView]:
    """Датчики трекера, которые хоть раз присылали данные (их ID приходят в payload, AGENTS 4, п. 33)."""
    seen = snapshot.seen.get(unit.unit_id, {})
    tracker_at = tracker_seen_at(snapshot, unit.unit_id)
    return [
        SensorView(unit, sensor, seen_at, tracker_at) for sensor, seen_at in seen.items() if is_physical_sensor(sensor)
    ]


def plan_sensors(snapshot: SilenceSnapshot, unit: UnitWatch, plan: SilencePlan) -> None:
    """FR-9 по каждому датчику трекера."""
    for view in sensors_of(snapshot, unit):
        _plan_sensor(snapshot, view, plan)


def _plan_sensor(snapshot: SilenceSnapshot, view: SensorView, plan: SilencePlan) -> None:
    latest = snapshot.latest.get(alert_key(FR_9, view.unit.unit_id, view.sensor))
    if latest is not None and is_open(latest):
        _follow_open(snapshot, view, latest, plan)
        return
    if not snapshot.opening_allowed or not _tracker_online(snapshot, view):
        return
    threshold = snapshot.ladder.first(SilenceSubject.SENSOR, view.unit.context)
    if threshold is None or view.gap < threshold.silence:
        return
    if latest is not None and latest.triggered_at >= view.silent_since:
        return  # этот эпизод уже давал алерт (закрыт вручную) — ждём данных от датчика
    plan.openings.append(SilenceOpening(SilenceSubject.SENSOR, view.unit, threshold, view.silent_since, view.sensor))


def _follow_open(snapshot: SilenceSnapshot, view: SensorView, alert: Alert, plan: SilencePlan) -> None:
    if view.sensor_seen_at > alert.triggered_at:
        plan.resolutions.append(SilenceResolution(alert, DATA_RECEIVED))
        return
    reached = snapshot.ladder.reached(SilenceSubject.SENSOR, view.unit.context, view.gap)
    if reached is not None and reached.level > 0:
        plan.level_ups.append(SilenceLevelUp(alert, view.unit, reached))


def _tracker_online(snapshot: SilenceSnapshot, view: SensorView) -> bool:
    # «Трекер на связи» (FR-9) — трекер не молчит по порогу FR-8 своего контекста.
    if view.tracker_seen_at is None:
        return False
    tracker_threshold = snapshot.ladder.first(SilenceSubject.TRACKER, view.unit.context)
    if tracker_threshold is None:
        return True
    tracker_since = silent_since(view.tracker_seen_at, view.unit.monitoring_since)
    return snapshot.now - tracker_since < tracker_threshold.silence
