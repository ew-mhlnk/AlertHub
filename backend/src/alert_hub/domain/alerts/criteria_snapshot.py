"""Снимок критериев рейса для алерта: разбор не зависит от поздних правок в TMS (ТЗ 6.1, Alert.criteria_snapshot)."""

from alert_hub.domain.binding.trip_binding import TripBinding
from alert_hub.domain.models.alert import CriteriaSnapshot


def snapshot_criteria(binding: TripBinding | None, compartment: int | None) -> CriteriaSnapshot:
    """Критерии задания (и камеры, если нарушение по камере) на момент срабатывания."""
    if binding is None:
        return CriteriaSnapshot()
    leg = binding.leg
    if leg is None:
        return CriteriaSnapshot(tms_trip_id=binding.trip.tms_trip_id)
    criteria = leg.criteria_for(compartment) if compartment is not None else None
    return CriteriaSnapshot(
        tms_trip_id=binding.trip.tms_trip_id,
        tms_leg_id=leg.tms_leg_id,
        tms_order_id=leg.tms_order_id,
        temp_min=criteria.temp_min if criteria else None,
        temp_max=criteria.temp_max if criteria else None,
        setpoint=criteria.setpoint if criteria else None,
        setpoint_tolerance=criteria.setpoint_tolerance if criteria else None,
        reefer_mode=leg.reefer_mode.value if leg.reefer_mode else None,
    )
