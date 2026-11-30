"""PostgreSQL: показания для правил, таблица telemetry_readings (FR-12; AGENTS 4, пп. 6, 20)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.rules_store import ReadingWindow
from alert_hub.domain.models.reading import Reading, Signal

_COLUMNS = (
    "message_id, unit_id, signal, sensor, compartment, numeric_value, state_value, lat, lon, recorded_at, received_at"
)

_ADD = text(
    f"INSERT INTO telemetry_readings ({_COLUMNS}) VALUES (:message_id, :unit_id, :signal, :sensor, :compartment, "
    ":numeric_value, :state_value, :lat, :lon, :recorded_at, :received_at) ON CONFLICT DO NOTHING"
)
# until IS NULL — окно открыто вправо (трекер ещё на рейсе). Порядок по recorded_at, а не по приходу (FR-12).
_WINDOW = text(
    f"SELECT {_COLUMNS} FROM telemetry_readings WHERE unit_id = :unit_id AND signal = ANY(:signals) "
    "AND recorded_at >= :since AND (CAST(:until AS timestamptz) IS NULL OR recorded_at < :until) "
    "ORDER BY recorded_at, message_id"
)
_LATEST = text(
    "SELECT max(recorded_at) AS latest FROM telemetry_readings WHERE unit_id = :unit_id AND recorded_at >= :since "
    "AND (CAST(:until AS timestamptz) IS NULL OR recorded_at < :until)"
)


class SqlReadings:
    """Реализация ReadingRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add_all(self, readings: Sequence[Reading]) -> None:
        """Сохраняет показания пачкой; повтор той же записи игнорируется."""
        if not readings:
            return
        await self._connection.execute(_ADD, [_parameters(reading) for reading in readings])

    async def window(self, query: ReadingWindow) -> Sequence[Reading]:
        """Показания окна по возрастанию recorded_at."""
        rows = await self._connection.execute(
            _WINDOW,
            {
                "unit_id": query.unit_id,
                "signals": sorted(signal.value for signal in query.signals),
                "since": query.since,
                "until": query.until,
            },
        )
        return [_reading(row) for row in rows]

    async def latest_recorded_at(self, unit_id: str, since: datetime, until: datetime | None) -> datetime | None:
        """Последнее показание трекера в интервале."""
        row = (await self._connection.execute(_LATEST, {"unit_id": unit_id, "since": since, "until": until})).first()
        return None if row is None else row.latest


def _parameters(reading: Reading) -> dict[str, Any]:
    return {
        "message_id": reading.message_id,
        "unit_id": reading.unit_id,
        "signal": reading.signal.value,
        "sensor": reading.sensor,
        "compartment": reading.compartment,
        "numeric_value": reading.numeric_value,
        "state_value": reading.state_value,
        "lat": reading.lat,
        "lon": reading.lon,
        "recorded_at": reading.recorded_at,
        "received_at": reading.received_at,
    }


def _reading(row: Row[Any]) -> Reading:
    return Reading(
        message_id=row.message_id,
        unit_id=row.unit_id,
        signal=Signal(row.signal),
        sensor=row.sensor,
        recorded_at=row.recorded_at,
        received_at=row.received_at,
        compartment=row.compartment,
        numeric_value=row.numeric_value,
        state_value=row.state_value,
        lat=row.lat,
        lon=row.lon,
    )
