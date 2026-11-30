"""События TmsBridge для тестов — теми же функциями, что строит заглушка (mocks/tms_mock/events.py)."""

import json
from datetime import datetime

from alert_hub.application.ports.telemetry import RawTelemetry, TelemetryOrigin
from shared.clock import to_contract_time
from tms_mock import events

TRAILER = "4001"


def trip_event(event: str, planned_start: datetime, changed_at: datetime, tms_trip_id: str = "T-100") -> RawTelemetry:
    """trip.opened / updated / closed с типовым снимком заглушки (прицеп 4001, рефзадание на две камеры)."""
    body = events.trip_event(event, tms_trip_id, events.sample_trip_snapshot(planned_start), changed_at)
    return RawTelemetry(event, json.dumps(body).encode(), TelemetryOrigin.BROKER)


def order_cancelled(cancelled_at: datetime, tms_order_id: str = "660001", tms_trip_id: str = "T-100") -> RawTelemetry:
    """order.cancelled по заказу задания."""
    snapshot = {"tms_order_id": tms_order_id, "cancelled_at": to_contract_time(cancelled_at)}
    body = events.trip_event("order.cancelled", tms_trip_id, snapshot, cancelled_at)
    return RawTelemetry("order.cancelled", json.dumps(body).encode(), TelemetryOrigin.BROKER)
