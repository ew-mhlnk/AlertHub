"""Трекер PFT, его счётчик seq и последние данные по датчикам (ТЗ 5.1, 6.1; AGENTS 4, пп. 3, 12, 19)."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Unit:
    """Трекер PFT. Режим обслуживания включается через API, в TMS и PFT его нет (FR-16)."""

    unit_id: str
    plate: str | None
    tms_trailer_id: str | None
    maintenance_mode: bool
    maintenance_until: datetime | None


@dataclass(frozen=True, slots=True)
class UnitSequence:
    """Последний seq трекера. seq сквозной по трекеру, поэтому хранится здесь, а не по датчику (AGENTS 4, п. 3).

    last_seq — наибольший seq, который Alert Hub уже получил или поставил на дозапрос.
    epoch растёт при сбросе счётчика (замена или перепрошивка трекера, AGENTS 4, п. 19).
    last_recorded_at — recorded_at самого нового сообщения: по нему отличают сброс от опоздавшего сообщения.
    """

    unit_id: str
    epoch: int
    last_seq: int
    last_recorded_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class LastSeen:
    """Когда датчик трекера последний раз присылал данные — для контроля молчания (FR-8, FR-9)."""

    unit_id: str
    sensor: str
    last_recorded_at: datetime
    last_received_at: datetime
