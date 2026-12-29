"""Строки view TMS в виде типов: дальше этого файла имён колонок Oracle нет."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

WAYBILL_ISSUED = 2
"""TPUTLIST.STATUS «выданный»: рейс выполняется."""
WAYBILL_FINISHED = frozenset({3, 4})
"""«Закрытый» и «архивный»: рейс закончен."""

Row = Mapping[str, Any]


class TripState(StrEnum):
    """Состояние рейса для Alert Hub."""

    OPEN = "open"
    CLOSED = "closed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class TmsTrip:
    """Рейс, прочитанный из V_ALERT_TRIP. header — общие поля рейса, legs — строки заданий по порядку добавления.

    read_at — время чтения по часам Oracle, оно же версия снимка (D-12).
    """

    trip_id: str
    read_at: datetime
    header: Row
    legs: tuple[Row, ...]

    @property
    def state(self) -> TripState:
        """Свободный или испорченный путевой лист у начатого рейса — это отмена старта (D-11)."""
        status = self.header["WAYBILL_STATUS"]
        if self.header["DATE_END"] is not None or status in WAYBILL_FINISHED:
            return TripState.CLOSED
        return TripState.OPEN if status == WAYBILL_ISSUED else TripState.CANCELLED

    @property
    def employee_ids(self) -> frozenset[int]:
        """Водители и менеджеры рейса (TSOTR.ID)."""
        people = [self.header["DRIVER1_ID"], self.header["DRIVER2_ID"], *(leg["MANAGER_ID"] for leg in self.legs)]
        return frozenset(int(person) for person in people if person is not None)


def group_trips(rows: Sequence[Row]) -> list[TmsTrip]:
    """Собирает строки «задание» в рейсы. Рейс без начала пропускается: контролировать его не с чего."""
    by_trip: dict[int, list[Row]] = {}
    for row in rows:
        if row["DATE_START"] is not None:
            by_trip.setdefault(int(row["TRIP_ID"]), []).append(row)
    return [_trip(trip_id, trip_rows) for trip_id, trip_rows in by_trip.items()]


def _trip(trip_id: int, rows: list[Row]) -> TmsTrip:
    legs = sorted((row for row in rows if row["LEG_ID"] is not None), key=lambda row: int(row["LEG_ID"]))
    return TmsTrip(str(trip_id), rows[0]["READ_AT"], rows[0], tuple(legs))
