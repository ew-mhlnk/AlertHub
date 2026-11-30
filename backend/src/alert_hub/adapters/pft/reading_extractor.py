"""payload сообщения PFT → показания для правил (ТЗ 5.2; этап 2). Схема уже проверена парсером."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from alert_hub.domain.models.reading import Reading, Signal
from alert_hub.domain.models.telemetry import TelemetryKind

REEFER_SENSOR = "reefer"
"""У установки нет своего ID датчика в payload: её показания подписываются так (как в LastSeen, AGENTS 4, п. 33)."""

_TRIGGER_SIGNALS = {TelemetryKind.PANIC_BUTTON: Signal.PANIC_BUTTON, TelemetryKind.CARGO_ALARM: Signal.CARGO_ALARM}
_CHANGE_SIGNALS = {"mode": Signal.REEFER_MODE, "setpoint": Signal.SETPOINT, "power": Signal.COMPARTMENT_POWER}


@dataclass(frozen=True, slots=True)
class Envelope:
    """Поля конверта, общие для всех показаний сообщения."""

    message_id: UUID
    unit_id: str
    recorded_at: datetime
    received_at: datetime
    lat: float | None
    lon: float | None

    def reading(self, signal: Signal, sensor: str, **values: Any) -> Reading:
        """Показание сообщения: значения (compartment, numeric_value, state_value) — по типу сигнала."""
        return Reading(
            message_id=self.message_id,
            unit_id=self.unit_id,
            signal=signal,
            sensor=sensor,
            recorded_at=self.recorded_at,
            received_at=self.received_at,
            lat=self.lat,
            lon=self.lon,
            **values,
        )


def extract_readings(kind: TelemetryKind, envelope: Envelope, payload: dict[str, Any]) -> tuple[Reading, ...]:
    """Показания сообщения. Координаты (position) и отказ датчика (sensor_fault) правилам этапа 2 не нужны."""
    extractor = _EXTRACTORS.get(kind)
    return () if extractor is None else extractor(kind, envelope, payload)


def _temperature(_kind: TelemetryKind, envelope: Envelope, payload: dict[str, Any]) -> tuple[Reading, ...]:
    return tuple(
        envelope.reading(
            Signal.TEMPERATURE, str(item["sensor"]), compartment=item["compartment"], numeric_value=float(item["value"])
        )  # fmt: skip
        for item in payload["compartments"]
    )


def _door(_kind: TelemetryKind, envelope: Envelope, payload: dict[str, Any]) -> tuple[Reading, ...]:
    return (envelope.reading(Signal.DOOR, str(payload["sensor"]), state_value=payload["state"]),)


def _trigger(kind: TelemetryKind, envelope: Envelope, payload: dict[str, Any]) -> tuple[Reading, ...]:
    return (envelope.reading(_TRIGGER_SIGNALS[kind], kind.value, state_value=payload["state"]),)


def _reefer_snapshot(_kind: TelemetryKind, envelope: Envelope, payload: dict[str, Any]) -> tuple[Reading, ...]:
    # UNIT_POWER есть только в полном снимке: по нему FR-1c понимает, что перечислены все камеры.
    readings = [
        envelope.reading(Signal.UNIT_POWER, REEFER_SENSOR, state_value=payload["power"]),
        envelope.reading(Signal.REEFER_MODE, REEFER_SENSOR, state_value=payload["mode"]),
    ]
    for item in payload["compartments"]:
        compartment = item["compartment"]
        readings.append(envelope.reading(Signal.COMPARTMENT_POWER, REEFER_SENSOR, compartment=compartment,
                                         state_value=item["power"]))  # fmt: skip
        readings.append(envelope.reading(Signal.SETPOINT, REEFER_SENSOR, compartment=compartment,
                                         numeric_value=float(item["setpoint"])))  # fmt: skip
    return tuple(readings)


def _reefer_change(_kind: TelemetryKind, envelope: Envelope, payload: dict[str, Any]) -> tuple[Reading, ...]:
    signal = _CHANGE_SIGNALS[payload["field"]]
    compartment = payload.get("compartment")
    if signal is Signal.SETPOINT:
        value = float(payload["value"])
        return (envelope.reading(signal, REEFER_SENSOR, compartment=compartment, numeric_value=value),)
    return (envelope.reading(signal, REEFER_SENSOR, compartment=compartment, state_value=str(payload["value"])),)


_Extractor = Callable[[TelemetryKind, Envelope, dict[str, Any]], tuple[Reading, ...]]
_EXTRACTORS: dict[TelemetryKind, _Extractor] = {
    TelemetryKind.TEMPERATURE: _temperature,
    TelemetryKind.REEFER: _reefer_snapshot,
    TelemetryKind.REEFER_CHANGE: _reefer_change,
    TelemetryKind.DOOR: _door,
    TelemetryKind.PANIC_BUTTON: _trigger,
    TelemetryKind.CARGO_ALARM: _trigger,
}
