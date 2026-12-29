"""Что изменилось в рейсе с прошлой отправки и какие события об этом отправить (ТЗ 5.7; AGENTS 4, п. 13)."""

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from tms_bridge.snapshot import Snapshot, is_cancelled
from tms_bridge.tms_rows import TmsTrip, TripState
from tms_bridge.tms_time import local_to_contract, to_contract

SCHEMA_VERSION = "1.1"
MESSAGE_ID_NAMESPACE = uuid.UUID("6f1c2a52-6a39-4d56-9a6c-3b1d1f6c8e10")
VERSION_STEP = datetime.resolution


@dataclass(frozen=True, slots=True)
class PublishedTrip:
    """Что о рейсе уже знает Alert Hub. Хранится отпечаток, а не снимок: в снимке есть личные данные."""

    trip_id: str
    state: TripState
    content_hash: str
    cancelled_orders: frozenset[str]
    version: datetime


@dataclass(frozen=True, slots=True)
class BridgeEvent:
    """Готовое сообщение для tms.events. routing_key равен полю event."""

    routing_key: str
    body: dict[str, Any]


@dataclass(frozen=True, slots=True)
class TripChange:
    """События рейса по порядку и то, что нужно запомнить после их отправки."""

    events: tuple[BridgeEvent, ...]
    published: PublishedTrip


@dataclass(frozen=True, slots=True)
class CurrentTrip:
    """Рейс, как он сейчас выглядит в TMS, вместе с готовым снимком."""

    trip: TmsTrip
    snapshot: Snapshot
    zone: tzinfo


def change_of(previous: PublishedTrip | None, current: CurrentTrip) -> TripChange | None:
    """События по рейсу, который есть в TMS, или None, если отправлять нечего.

    Рейс, о котором Alert Hub не знает, интересен только открытым: старые закрытые рейсы не пересылаем.
    """
    was_open = previous is not None and previous.state is TripState.OPEN
    state = current.trip.state
    content_hash = _hash(current.snapshot)
    if not was_open and state is not TripState.OPEN:
        return None
    if previous is not None and was_open and state is TripState.OPEN and previous.content_hash == content_hash:
        return None
    if state is TripState.CANCELLED and previous is not None:
        return cancellation_of(previous, current.trip.read_at)
    version = _next_version(previous, current.trip.read_at)
    cancelled = {str(int(leg["ORDER_ID"])): leg["CANCELLED_AT"] for leg in current.trip.legs if is_cancelled(leg)}
    published = PublishedTrip(current.trip.trip_id, state, content_hash, frozenset(cancelled), version)
    known = previous.cancelled_orders if previous is not None and was_open else frozenset(cancelled)
    events = [
        _order_cancelled(published, order_id, local_to_contract(cancelled_at, current.zone))
        for order_id, cancelled_at in cancelled.items()
        if order_id not in known
    ]
    name = _event_name(was_open, state)
    events.append(_event(published, name, current.snapshot))
    return TripChange(tuple(events), published)


def cancellation_of(previous: PublishedTrip, read_at: datetime) -> TripChange:
    """trip.cancelled: открытый рейс удалили или водитель отменил старт (D-11)."""
    version = _next_version(previous, read_at)
    published = PublishedTrip(previous.trip_id, TripState.CANCELLED, "", frozenset(), version)
    event = _event(published, "trip.cancelled", {"cancelled_at": to_contract(version)})
    return TripChange((event,), published)


def _event_name(was_open: bool, state: TripState) -> str:
    if state is TripState.CLOSED:
        return "trip.closed"
    return "trip.updated" if was_open else "trip.opened"


def _order_cancelled(trip: PublishedTrip, order_id: str, cancelled_at: str | None) -> BridgeEvent:
    snapshot = {"tms_order_id": order_id, "cancelled_at": cancelled_at or to_contract(trip.version)}
    return _event(trip, "order.cancelled", snapshot, order_id)


def _event(trip: PublishedTrip, name: str, snapshot: Snapshot, order_id: str | None = None) -> BridgeEvent:
    version = to_contract(trip.version)
    parts = [trip.trip_id, name, version, *([order_id] if order_id else [])]
    body = {
        "schema_version": SCHEMA_VERSION,
        "message_id": str(uuid.uuid5(MESSAGE_ID_NAMESPACE, "|".join(parts))),
        "event": name,
        "tms_trip_id": trip.trip_id,
        "snapshot_version": version,
        "occurred_at": version,
        "snapshot": snapshot,
    }
    return BridgeEvent(name, body)


def _next_version(previous: PublishedTrip | None, read_at: datetime) -> datetime:
    # Часы Oracle могли перевести назад: версия всё равно должна расти, иначе Alert Hub отбросит событие.
    return read_at if previous is None else max(read_at, previous.version + VERSION_STEP)


def _hash(snapshot: Snapshot) -> str:
    canonical = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()
