"""Проверка события TmsBridge по JSON Schema и разбор в доменное событие (ТЗ 5.6, 5.7; AGENTS 4, пп. 13, 28)."""

import json
from typing import Any
from uuid import UUID

from jsonschema.exceptions import best_match

from alert_hub.adapters.tms.contract import TmsContract
from alert_hub.adapters.tms.event_fields import employee_from, leg_from, optional_time_from, time_from
from alert_hub.application.ports.telemetry import InvalidTelemetryError
from alert_hub.application.ports.tms import TmsEvent
from alert_hub.domain.identity.tms_employee import EmployeeEvent
from alert_hub.domain.models.order_event import OrderEvent, OrderState
from alert_hub.domain.models.trip_event import (
    OrderCancellation,
    TripEvent,
    TripEventKind,
    TripSnapshot,
)

ORDER_UPDATED = "order.updated"
EMPLOYEE_UPDATED = "employee.updated"
_SNAPSHOT_KINDS = frozenset({TripEventKind.OPENED, TripEventKind.UPDATED, TripEventKind.CLOSED})


class JsonSchemaTripEventParser:
    """Реализация TripEventParser. Битое или неизвестное событие — InvalidTelemetryError (уйдёт в DLQ)."""

    def __init__(self, contract: TmsContract) -> None:
        self._contract = contract

    def parse(self, routing_key: str, body: bytes) -> TmsEvent:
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
        if routing_key == ORDER_UPDATED:
            return _order_event(document)
        if routing_key == EMPLOYEE_UPDATED:
            return _employee_event(document)
        return _trip_event(TripEventKind(routing_key), document)


def _trip_event(kind: TripEventKind, document: dict[str, Any]) -> TripEvent:
    snapshot = document["snapshot"]
    return TripEvent(
        message_id=UUID(document["message_id"]),
        kind=kind,
        tms_trip_id=document["tms_trip_id"],
        snapshot_version=time_from(document["snapshot_version"]),
        occurred_at=time_from(document["occurred_at"]),
        snapshot=_trip_snapshot(snapshot) if kind in _SNAPSHOT_KINDS else None,
        cancellation=_cancellation(snapshot) if kind is TripEventKind.ORDER_CANCELLED else None,
        cancelled_at=time_from(snapshot["cancelled_at"]) if kind is TripEventKind.CANCELLED else None,
    )


def _order_event(document: dict[str, Any]) -> OrderEvent:
    order_id, snapshot = document["tms_order_id"], document["snapshot"]
    state = OrderState(snapshot["state"])
    order = None
    if state is OrderState.WAITING:
        order = leg_from({**snapshot["order"], "tms_leg_id": order_id, "tms_order_id": order_id, "sequence": 0})
    manager = snapshot.get("manager")
    return OrderEvent(
        message_id=UUID(document["message_id"]),
        tms_order_id=order_id,
        snapshot_version=time_from(document["snapshot_version"]),
        occurred_at=time_from(document["occurred_at"]),
        state=state,
        order=order,
        manager=None if manager is None else employee_from(manager),
    )


def _employee_event(document: dict[str, Any]) -> EmployeeEvent:
    snapshot = document["snapshot"]
    return EmployeeEvent(
        message_id=UUID(document["message_id"]),
        snapshot_version=time_from(document["snapshot_version"]),
        occurred_at=time_from(document["occurred_at"]),
        employee=employee_from({**snapshot, "tms_employee_id": document["tms_employee_id"]}),
        position_code=snapshot.get("position_code"),
        active=snapshot["active"],
        position_title=(snapshot.get("position_title") or "").strip() or None,
    )


def _decode(body: bytes) -> dict[str, Any]:
    try:
        document = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InvalidTelemetryError(f"Тело не является JSON: {error}") from error
    if not isinstance(document, dict):
        raise InvalidTelemetryError("Тело должно быть JSON-объектом")
    return document


def _trip_snapshot(snapshot: dict[str, Any]) -> TripSnapshot:
    trailer = snapshot["trailer"] or {}
    return TripSnapshot(
        planned_start=time_from(snapshot["planned_start"]),
        planned_end=optional_time_from(snapshot["planned_end"]),
        closed_at=optional_time_from(snapshot.get("closed_at")),
        tms_trailer_id=trailer.get("tms_trailer_id"),
        trailer_plate=trailer.get("plate"),
        legs=tuple(leg_from(leg) for leg in snapshot["legs"]),
        employees=tuple(employee_from(employee) for employee in snapshot.get("employees", ())),
        tms_tractor_id=snapshot.get("tractor_id"),
    )


def _cancellation(snapshot: dict[str, Any]) -> OrderCancellation:
    return OrderCancellation(tms_order_id=snapshot["tms_order_id"], cancelled_at=time_from(snapshot["cancelled_at"]))
