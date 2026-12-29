"""Общие части событий TmsBridge: время, сотрудник, поля заказа и точки (ТЗ 5.6; contracts/tms-events)."""

from datetime import datetime
from typing import Any

from alert_hub.domain.identity.tms_employee import TmsEmployee
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.models.trip import TripCriteria
from alert_hub.domain.models.trip_event import LegSnapshot, PointSnapshot


def time_from(value: str) -> datetime:
    """Время контракта: ISO 8601 в UTC."""
    return datetime.fromisoformat(value)


def optional_time_from(value: str | None) -> datetime | None:
    """То же для необязательного поля."""
    return None if value is None else time_from(value)


def employee_from(employee: dict[str, Any]) -> TmsEmployee:
    """Сотрудник рейса или заказа; в employee.updated роли нет."""
    # Контакты — персональные данные: дальше они идут только в карточку сотрудника (AGENTS 4, п. 23).
    return TmsEmployee(
        role=RecipientRole(employee["role"]) if "role" in employee else None,
        tms_employee_id=employee["tms_employee_id"],
        tabn=employee.get("tabn"),
        full_name=employee.get("full_name"),
        email=employee.get("email"),
        phone=employee.get("phone"),
    )


_MANDATORY_DATES = ("planned_loading_at", "planned_unloading_at")
"""null — менеджер не заполнил дату; поля нет вовсе — источник его не передаёт, просить не о чем."""


def leg_from(leg: dict[str, Any]) -> LegSnapshot:
    """Задание рейса. Заказ вне рейса приходит с теми же полями (D-18)."""
    return LegSnapshot(
        tms_leg_id=leg["tms_leg_id"],
        tms_order_id=leg["tms_order_id"],
        sequence=leg["sequence"],
        is_reefer=leg["is_reefer"],
        reefer_mode_code=leg["reefer_mode_code"],
        criteria=tuple(
            TripCriteria(item["compartment"], item["temp_min"], item["temp_max"], item["setpoint"], None)
            for item in leg["compartments"]
        ),
        loading_point=_point(leg["loading_point"]),
        unloading_point=_point(leg["unloading_point"]),
        unloaded_at=optional_time_from(leg.get("unloaded_at")),
        cancelled=leg.get("cancelled"),
        dates_missing=any(name in leg and leg[name] is None for name in _MANDATORY_DATES),
        order_created_at=optional_time_from(leg.get("order_created_at")),
    )


def _point(point: dict[str, Any] | None) -> PointSnapshot | None:
    if point is None:
        return None
    return PointSnapshot(
        point["tms_point_id"], _number(point["lat"]), _number(point["lon"]), _number(point["radius_m"])
    )


def _number(value: float | None) -> float | None:
    return None if value is None else float(value)
