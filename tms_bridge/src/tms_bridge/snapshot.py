"""Рейс TMS → снимок по contracts/tms-events.schema.json (ТЗ 5.6, 5.7; AGENTS 10, D-10…D-14)."""

import math
from collections.abc import Mapping
from datetime import tzinfo
from typing import Any

from tms_bridge.tms_rows import Row, TmsTrip
from tms_bridge.tms_time import local_to_contract

MODE_NONE = 1
"""REGIMHOU = 1 (none): груз без температуры — единственный случай, когда её не контролируем (D-13)."""
TRIP_STATUSES = range(4)

Snapshot = dict[str, Any]


def build_snapshot(trip: TmsTrip, employees: Mapping[int, Row], zone: tzinfo) -> Snapshot:
    """Полный снимок рейса. Сотрудник, которого нет среди работающих, в снимок не попадает."""
    header = trip.header
    status = _integer(header["TRIP_STATUS"])
    legs = [_leg(row, sequence, zone) for sequence, row in enumerate(trip.legs, start=1)]
    return {
        "status": status if status in TRIP_STATUSES else 0,
        "planned_start": local_to_contract(header["DATE_START"], zone),
        "planned_end": max((leg["planned_unloading_at"] for leg in legs if leg["planned_unloading_at"]), default=None),
        "closed_at": local_to_contract(header["DATE_END"], zone),
        "tms_waybill_id": _identifier(header["WAYBILL_ID"]),
        "tractor_id": _identifier(header["TRACTOR_ID"]),
        "trailer": _trailer(header),
        "legs": legs,
        "employees": _employees(trip, employees),
    }


def _trailer(header: Row) -> Snapshot | None:
    trailer_id = _identifier(header["TRAILER_ID"])
    return None if trailer_id is None else {"tms_trailer_id": trailer_id, "plate": header["TRAILER_PLATE"]}


def _leg(row: Row, sequence: int, zone: tzinfo) -> Snapshot:
    return {
        "tms_leg_id": _identifier(row["LEG_ID"]),
        "tms_order_id": _identifier(row["ORDER_ID"]),
        "sequence": sequence,
        **_order_fields(row, zone),
        "unloaded_at": local_to_contract(row["UNLOADED"], zone),
        "cancelled": is_cancelled(row),
    }


def _order_fields(row: Row, zone: tzinfo) -> Snapshot:
    # Поля самого заказа: в V_ALERT_TRIP и V_ALERT_ORDER колонки называются одинаково.
    mode = _integer(row["REEFER_MODE"])
    return {
        "is_reefer": mode != MODE_NONE,
        "reefer_mode_code": mode,
        "compartments": _compartments(row),
        "loading_point": _point(row, "LOADING"),
        "unloading_point": _point(row, "UNLOADING"),
        "planned_loading_at": local_to_contract(row["PLANNED_LOADING"], zone),
        "planned_unloading_at": local_to_contract(row["PLANNED_UNLOADING"], zone),
        "order_created_at": local_to_contract(row["ORDER_CREATED"], zone),
    }


def order_snapshot(row: Row, manager: Row | None, zone: tzinfo) -> Snapshot:
    """Заказ, который ждёт рейса (order.updated). manager = None — логин автора не привязан к сотруднику (D-18)."""
    return {
        "state": "waiting",
        "order": _order_fields(row, zone),
        "manager": None if manager is None else _employee("manager", manager),
    }


def employee_snapshot(row: Row) -> Snapshot:
    """Работающий сотрудник (employee.updated, D-15)."""
    return {
        "active": True,
        **_person(row),
        "position_code": _identifier(row["POSITION_CODE"]),
        "position_title": row["POSITION_TITLE"],
    }


def is_cancelled(row: Row) -> bool:
    """Отменён ли заказ задания (TZACAZ.IS_CANCELLED)."""
    return bool(row["IS_CANCELLED"])


def _compartments(row: Row) -> list[Snapshot]:
    # Вторая камера есть, только если менеджер заполнил хоть одно её поле: BITERMO этого не показывает (D-13).
    second = any(row[f"{name}_2"] for name in ("SETPOINT", "TEMP_MIN", "TEMP_MAX"))
    return [_compartment(row, number) for number in ((1, 2) if second else (1,))]


def _compartment(row: Row, number: int) -> Snapshot:
    temp_min, temp_max = _whole_range(row[f"TEMP_MIN_{number}"], row[f"TEMP_MAX_{number}"])
    return {
        "compartment": number,
        "setpoint": _integer(row[f"SETPOINT_{number}"]),
        "temp_min": temp_min,
        "temp_max": temp_max,
    }


def _whole_range(low: float | None, high: float | None) -> tuple[int | None, int | None]:
    # Контракт принимает целые градусы. Дробную границу сужаем: лишняя проверка груза лучше пропущенной.
    narrow = (None if low is None else math.ceil(low), None if high is None else math.floor(high))
    if low is None or high is None or low > high or math.ceil(low) <= math.floor(high):
        return narrow
    # Внутри 2,2…2,8 целых градусов нет: сужение дало бы «от 3 до 2», и нарушением стало бы любое показание.
    return math.floor(low), math.ceil(high)


def _point(row: Row, kind: str) -> Snapshot | None:
    point_id = _identifier(row[f"{kind}_POINT_ID"])
    if point_id is None:
        return None
    lat, lon, radius = row[f"{kind}_LAT"], row[f"{kind}_LON"], row[f"{kind}_RADIUS"]
    # В TMS «координат нет» — это 0 или пусто. Невозможные координаты тоже считаем незаполненными.
    has_position = bool(lat) and bool(lon) and abs(lat) <= 90 and abs(lon) <= 180
    return {
        "tms_point_id": point_id,
        "lat": float(lat) if has_position else None,
        "lon": float(lon) if has_position else None,
        "radius_m": float(radius) if radius and radius > 0 else None,
    }


def _employees(trip: TmsTrip, employees: Mapping[int, Row]) -> list[Snapshot]:
    drivers = [trip.header["DRIVER1_ID"], trip.header["DRIVER2_ID"]]
    managers = [leg["MANAGER_ID"] for leg in trip.legs]
    people = [("driver", person) for person in drivers] + [("manager", person) for person in managers]
    unique = dict.fromkeys((role, int(person)) for role, person in people if person is not None)
    return [_employee(role, employees[person]) for role, person in unique if person in employees]


def _employee(role: str, row: Row) -> Snapshot:
    return {
        "role": role,
        "tms_employee_id": _identifier(row["EMPLOYEE_ID"]),
        **_person(row),
    }


def _person(row: Row) -> Snapshot:
    return {
        "tabn": _identifier(row["TABN"]),
        "full_name": row["FULL_NAME"],
        "email": row["EMAIL"],
        "phone": _identifier(row["PHONE"]),
    }


def _identifier(value: Any) -> str | None:
    # Ключи TMS — NUMBER; в контракте это строки, чтобы не терять разряды.
    return None if value is None else str(int(value))


def _integer(value: Any) -> int | None:
    return None if value is None else round(value)
