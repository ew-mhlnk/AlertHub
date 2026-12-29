"""Построение событий trip.*, order.* и employee.* по контракту contracts/tms-events.schema.json."""

import uuid
from datetime import datetime, timedelta

from shared.clock import to_contract_time

SCHEMA_VERSION = "1.0"
MESSAGE_ID_NAMESPACE = uuid.UUID("6f1c2a52-6a39-4d56-9a6c-3b1d1f6c8e10")
ORDER_FIELDS = (
    "is_reefer",
    "reefer_mode_code",
    "compartments",
    "loading_point",
    "unloading_point",
    "planned_loading_at",
    "planned_unloading_at",
    "order_created_at",
)


def deterministic_message_id(tms_trip_id: str, event: str, snapshot_version: str) -> str:
    """uuid5(tms_trip_id + event + snapshot_version): повтор отправки даёт тот же ID (AGENTS 4, п. 13)."""
    return str(uuid.uuid5(MESSAGE_ID_NAMESPACE, f"{tms_trip_id}|{event}|{snapshot_version}"))


def sample_trip_snapshot(planned_start: datetime) -> dict[str, object]:
    """Рейс с одним рефзаданием на две камеры: +2…+6 °C и −20…−16 °C, режим REGIMHOU = 3 (Continuous)."""
    return {
        "status": 1,
        "planned_start": to_contract_time(planned_start),
        "planned_end": to_contract_time(planned_start + timedelta(hours=8)),
        "closed_at": None,
        "tms_waybill_id": "77001",
        "tractor_id": "3001",
        "trailer": {"tms_trailer_id": "4001", "plate": "АА1234-7"},
        "legs": [
            _sample_leg(planned_start),
        ],
        "employees": [
            {"role": "driver", "tms_employee_id": "1042", "tabn": "000123", "full_name": "Тестовый Водитель"},
            {"role": "manager", "tms_employee_id": "2001", "tabn": "000456", "full_name": "Тестовый Менеджер"},
        ],
    }


def _sample_leg(planned_start: datetime) -> dict[str, object]:
    point_loading = {"tms_point_id": "501", "lat": 53.9006, "lon": 27.5590, "radius_m": 300}
    point_unloading = {"tms_point_id": "502", "lat": 52.4345, "lon": 30.9754, "radius_m": 300}
    return {
        "tms_leg_id": "880001",
        "tms_order_id": "660001",
        "sequence": 1,
        "is_reefer": True,
        "reefer_mode_code": 3,
        "compartments": [
            {"compartment": 1, "setpoint": 4, "temp_min": 2, "temp_max": 6},
            {"compartment": 2, "setpoint": -18, "temp_min": -20, "temp_max": -16},
        ],
        "loading_point": point_loading,
        "unloading_point": point_unloading,
        "planned_loading_at": to_contract_time(planned_start + timedelta(hours=1)),
        "planned_unloading_at": to_contract_time(planned_start + timedelta(hours=8)),
        "unloaded_at": None,
        "cancelled": False,
        "order_created_at": to_contract_time(planned_start - timedelta(days=1)),
        "manager_oracle_user": "MANAGER1",
    }


def trip_event(event: str, tms_trip_id: str, snapshot: dict[str, object], changed_at: datetime) -> dict[str, object]:
    """Событие рейса со снимком; snapshot_version — время чтения снимка (D-12)."""
    return _event(event, ("tms_trip_id", tms_trip_id), snapshot, changed_at)


def order_event(
    tms_order_id: str, state: str, changed_at: datetime, order: dict[str, object] | None = None
) -> dict[str, object]:
    """order.updated: заказ вне открытого рейса (D-18). Поля заказа и менеджер нужны только ждущему (waiting)."""
    snapshot: dict[str, object] = {"state": state}
    if state == "waiting":
        manager = {"role": "manager", "tms_employee_id": "2001", "tabn": "000456", "full_name": "Тестовый Менеджер"}
        snapshot |= {"order": order or sample_order(changed_at), "manager": manager}
    return _event("order.updated", ("tms_order_id", tms_order_id), snapshot, changed_at)


def sample_order(planned_start: datetime) -> dict[str, object]:
    """Поля того же заказа, что и в образце рейса."""
    leg = _sample_leg(planned_start)
    return {name: leg[name] for name in ORDER_FIELDS}


def employee_event(tms_employee_id: str, snapshot: dict[str, object], changed_at: datetime) -> dict[str, object]:
    """employee.updated: сотрудник TMS, в том числе вне рейсов (D-15)."""
    return _event("employee.updated", ("tms_employee_id", tms_employee_id), snapshot, changed_at)


def _event(
    event: str, subject: tuple[str, str], snapshot: dict[str, object], changed_at: datetime
) -> dict[str, object]:
    snapshot_version = to_contract_time(changed_at)
    field, subject_id = subject
    return {
        "schema_version": SCHEMA_VERSION,
        "message_id": deterministic_message_id(subject_id, event, snapshot_version),
        "event": event,
        field: subject_id,
        "snapshot_version": snapshot_version,
        "occurred_at": snapshot_version,
        "snapshot": snapshot,
    }
