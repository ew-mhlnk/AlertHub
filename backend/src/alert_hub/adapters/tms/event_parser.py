"""Проверка события TmsBridge по JSON Schema и разбор в TripEvent (ТЗ 5.6, 5.7; AGENTS 4, пп. 13, 28)."""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from jsonschema.exceptions import best_match

from alert_hub.adapters.tms.contract import TmsContract
from alert_hub.application.ports.telemetry import InvalidTelemetryError
from alert_hub.domain.identity.tms_employee import TmsEmployee
from alert_hub.domain.models.enums import RecipientRole
from alert_hub.domain.models.trip import TripCriteria
from alert_hub.domain.models.trip_event import (
    LegSnapshot,
    OrderCancellation,
    PointSnapshot,
    TripEvent,
    TripEventKind,
    TripSnapshot,
)

_SNAPSHOT_KINDS = frozenset({TripEventKind.OPENED, TripEventKind.UPDATED, TripEventKind.CLOSED})


class JsonSchemaTripEventParser:
    """Реализация TripEventParser. Битое или неизвестное событие — InvalidTelemetryError (уйдёт в DLQ)."""

    def __init__(self, contract: TmsContract) -> None:
        self._contract = contract

    def parse(self, routing_key: str, body: bytes) -> TripEvent:
        """Проверяет событие и возвращает его в виде доменной модели."""
        validator = self._contract.validator_for_routing_key(routing_key)
        if validator is None:
            raise InvalidTelemetryError(f"Неизвестный routing key {routing_key}")
        document = _decode(body)
        problem = best_match(validator.iter_errors(document))
        if problem is not None:
            location = "/".join(str(part) for part in problem.absolute_path) or "(корень)"
            message_id = document.get("message_id")
            raise InvalidTelemetryError(f"{location}: {problem.message}", str(message_id)[:64] if message_id else None)
        if document["event"] != routing_key:
            raise InvalidTelemetryError(f"Поле event {document['event']} не совпадает с routing key {routing_key}")
        kind = TripEventKind(routing_key)
        snapshot = document["snapshot"]
        return TripEvent(
            message_id=UUID(document["message_id"]),
            kind=kind,
            tms_trip_id=document["tms_trip_id"],
            snapshot_version=_time(document["snapshot_version"]),
            occurred_at=_time(document["occurred_at"]),
            snapshot=_trip_snapshot(snapshot) if kind in _SNAPSHOT_KINDS else None,
            cancellation=_cancellation(snapshot) if kind is TripEventKind.ORDER_CANCELLED else None,
            cancelled_at=_time(snapshot["cancelled_at"]) if kind is TripEventKind.CANCELLED else None,
        )


def _decode(body: bytes) -> dict[str, Any]:
    try:
        document = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InvalidTelemetryError(f"Тело не является JSON: {error}") from error
    if not isinstance(document, dict):
        raise InvalidTelemetryError("Тело должно быть JSON-объектом")
    return document


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _optional_time(value: str | None) -> datetime | None:
    return None if value is None else _time(value)


def _trip_snapshot(snapshot: dict[str, Any]) -> TripSnapshot:
    trailer = snapshot["trailer"] or {}
    return TripSnapshot(
        planned_start=_time(snapshot["planned_start"]),
        planned_end=_optional_time(snapshot["planned_end"]),
        closed_at=_optional_time(snapshot.get("closed_at")),
        tms_trailer_id=trailer.get("tms_trailer_id"),
        trailer_plate=trailer.get("plate"),
        legs=tuple(_leg(leg) for leg in snapshot["legs"]),
        employees=tuple(_employee(employee) for employee in snapshot.get("employees", ())),
        tms_tractor_id=snapshot.get("tractor_id"),
    )


def _employee(employee: dict[str, Any]) -> TmsEmployee:
    # Контакты — персональные данные: дальше они идут только в карточку сотрудника (AGENTS 4, п. 23).
    return TmsEmployee(
        role=RecipientRole(employee["role"]),
        tms_employee_id=employee["tms_employee_id"],
        tabn=employee["tabn"],
        full_name=employee.get("full_name"),
        email=employee.get("email"),
        phone=employee.get("phone"),
    )


_MANDATORY_DATES = ("planned_loading_at", "planned_unloading_at")
"""null — менеджер не заполнил дату; поля нет вовсе — источник его не передаёт, просить не о чем."""


def _leg(leg: dict[str, Any]) -> LegSnapshot:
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
        unloaded_at=_optional_time(leg.get("unloaded_at")),
        cancelled=leg.get("cancelled"),
        dates_missing=any(name in leg and leg[name] is None for name in _MANDATORY_DATES),
        order_created_at=_optional_time(leg.get("order_created_at")),
    )


def _point(point: dict[str, Any] | None) -> PointSnapshot | None:
    if point is None:
        return None
    return PointSnapshot(
        point["tms_point_id"], _number(point["lat"]), _number(point["lon"]), _number(point["radius_m"])
    )


def _number(value: float | None) -> float | None:
    return None if value is None else float(value)


def _cancellation(snapshot: dict[str, Any]) -> OrderCancellation:
    return OrderCancellation(tms_order_id=snapshot["tms_order_id"], cancelled_at=_time(snapshot["cancelled_at"]))
