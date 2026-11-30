"""Отмена заказа: задание заказа отменяется, а если отменены все — рейс считается закрытым (AGENTS 4, п. 8)."""

from dataclasses import replace

from alert_hub.domain.binding.unit_periods import close_unit_periods
from alert_hub.domain.models.trip import LEG_CANCELLED, TRIP_CANCELLED, Trip
from alert_hub.domain.models.trip_event import OrderCancellation


def cancel_order_legs(trip: Trip, cancellation: OrderCancellation) -> Trip:
    """Рейс после order.cancelled. Задания других заказов не меняются."""
    legs = tuple(
        replace(leg, status=LEG_CANCELLED) if leg.tms_order_id == cancellation.tms_order_id else leg
        for leg in trip.legs
    )
    if legs and all(leg.is_cancelled for leg in legs):
        # Все заказы рейса отменены: рейс обрабатывается как закрытый, показания к нему больше не привязываются.
        periods = close_unit_periods(trip.unit_periods, cancellation.cancelled_at)
        return replace(trip, legs=legs, status=TRIP_CANCELLED, unit_periods=periods)
    return replace(trip, legs=legs)
