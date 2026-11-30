"""Переход на следующее задание рейса по выезду из геозоны выгрузки (AGENTS 4, п. 8, допущение до ответа бизнеса)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.domain.binding.geo import is_inside
from alert_hub.domain.models.enums import GeofenceKind
from alert_hub.domain.models.trip import GeoPoint, TripLeg


@dataclass(frozen=True, slots=True)
class LegProgress:
    """Что изменилось у задания: трекер въехал в зону выгрузки или выехал из неё (задание выполнено)."""

    leg_id: UUID
    unloading_entered_at: datetime | None = None
    completed_at: datetime | None = None


def leg_progress(leg: TripLeg, point: GeoPoint, recorded_at: datetime) -> LegProgress | None:
    """Новое состояние задания по точке трекера или None, если ничего не изменилось.

    Выезд засчитывается, только если трекер уже был в зоне выгрузки: точка «вне зоны» по дороге
    к выгрузке ничего не меняет. Показание старше въезда (опоздавшее) задание не завершает.
    """
    unloading = [geofence for geofence in leg.geofences if geofence.kind is GeofenceKind.UNLOADING]
    if not unloading or leg.completed_at is not None:
        return None
    inside = any(is_inside(geofence, point) for geofence in unloading)
    if inside and leg.unloading_entered_at is None:
        return LegProgress(leg_id=leg.id, unloading_entered_at=recorded_at)
    if inside or leg.unloading_entered_at is None or recorded_at <= leg.unloading_entered_at:
        return None
    return LegProgress(leg_id=leg.id, unloading_entered_at=leg.unloading_entered_at, completed_at=recorded_at)
