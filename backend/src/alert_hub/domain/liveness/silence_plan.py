"""План проверки молчания по всем трекерам: FR-8, FR-9, FR-10 и режим обслуживания (FR-16)."""

from alert_hub.domain.liveness.sensor_silence import plan_sensors, sensors_of
from alert_hub.domain.liveness.snapshot import (
    FR_8,
    FR_9,
    SilencePlan,
    SilenceResolution,
    SilenceSnapshot,
    UnitWatch,
    alert_key,
    is_open,
)
from alert_hub.domain.liveness.tracker_silence import plan_clock, plan_tracker

MAINTENANCE = "maintenance"
"""Причина авто-закрытия FR-8/FR-9: трекер переведён в режим обслуживания и не контролируется (FR-16)."""


def plan_silence(snapshot: SilenceSnapshot) -> SilencePlan:
    """Что открыть, закрыть и на какую ступень поднять. Ничего не пишет — только решает."""
    plan = SilencePlan()
    for unit in snapshot.units:
        plan_clock(snapshot, unit, plan)
        if unit.in_maintenance:
            _close_for_maintenance(snapshot, unit, plan)
            continue
        plan_tracker(snapshot, unit, plan)
        plan_sensors(snapshot, unit, plan)
    return plan


def _close_for_maintenance(snapshot: SilenceSnapshot, unit: UnitWatch, plan: SilencePlan) -> None:
    # FR-16: трекер на обслуживании не контролируется — открытые алерты молчания по нему больше не нужны.
    keys = [alert_key(FR_8, unit.unit_id)]
    keys.extend(alert_key(FR_9, unit.unit_id, view.sensor) for view in sensors_of(snapshot, unit))
    for key in keys:
        alert = snapshot.latest.get(key)
        if alert is not None and is_open(alert):
            plan.resolutions.append(SilenceResolution(alert, MAINTENANCE))
