"""Построение сообщений PFT по контракту contracts/pft-telemetry.schema.json."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import uuid4

from shared.clock import to_contract_time

SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class Position:
    """Координаты трекера."""

    lat: float
    lon: float


def envelope(unit_id: str, seq: int, recorded_at: datetime, position: Position) -> dict[str, object]:
    """Общие поля конверта; received_at чуть позже recorded_at, как у настоящего сервера PFT."""
    return {
        "schema_version": SCHEMA_VERSION,
        "message_id": str(uuid4()),
        "unit_id": unit_id,
        "seq": seq,
        "recorded_at": to_contract_time(recorded_at),
        "received_at": to_contract_time(recorded_at + timedelta(seconds=2)),
        "lat": position.lat,
        "lon": position.lon,
        "payload": {},
    }


def temperature(base: dict[str, object], values_by_compartment: dict[int, float]) -> dict[str, object]:
    """telemetry.reading.temperature: по одному датчику на камеру."""
    compartments = [
        {"compartment": number, "sensor": f"t{number}", "value": round(value, 1)}
        for number, value in sorted(values_by_compartment.items())
    ]
    return {**base, "payload": {"compartments": compartments}}


def reefer(base: dict[str, object], mode: str, setpoints: dict[int, int]) -> dict[str, object]:
    """telemetry.reading.reefer: установка включена, режим один на все камеры."""
    compartments = [
        {"compartment": number, "power": "on", "setpoint": setpoint} for number, setpoint in sorted(setpoints.items())
    ]
    return {**base, "payload": {"power": "on", "mode": mode, "compartments": compartments}}


def door(base: dict[str, object], state: str, previous_state: str | None) -> dict[str, object]:
    """telemetry.event.door."""
    return {**base, "payload": {"sensor": "door1", "state": state, "previous_state": previous_state}}


def trigger(base: dict[str, object], state: str) -> dict[str, object]:
    """telemetry.event.panic_button и telemetry.event.cargo_alarm."""
    return {**base, "payload": {"state": state}}


def heartbeat(sent_at: datetime) -> dict[str, object]:
    """pft.heartbeat — без unit_id и seq."""
    return {"schema_version": SCHEMA_VERSION, "message_id": str(uuid4()), "sent_at": to_contract_time(sent_at)}
