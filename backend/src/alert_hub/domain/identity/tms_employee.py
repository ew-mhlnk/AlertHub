"""Ответственный по рейсу, как его прислал TmsBridge в снимке рейса (ТЗ 5.6, 5.9; contracts/tms-events)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from alert_hub.domain.models.enums import RecipientRole


class IdentityProblem(StrEnum):
    """Почему сотрудник не может получать алерты: нет табельного номера или он дублируется (5.9)."""

    MISSING_TABN = "missing_tabn"
    DUPLICATE_TABN = "duplicate_tabn"


@dataclass(frozen=True, slots=True)
class TmsEmployee:
    """Сотрудник TMS. Контакты — персональные данные: в логи и журналы не пишутся (AGENTS 4, п. 23)."""

    role: RecipientRole | None
    """Роль в рейсе или заказе. None — сотрудник пришёл из общего списка TMS (D-15)."""
    tms_employee_id: str
    tabn: str | None
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None


@dataclass(frozen=True, slots=True)
class EmployeeEvent:
    """Событие employee.updated: сотрудник, участвует он в рейсах или нет (D-15).

    position_code — TSOTR.KDOL, по нему сотрудник входит в роль (D-16), position_title — её название для
    консоли. active = False — уволен.
    """

    message_id: UUID
    snapshot_version: datetime
    occurred_at: datetime
    employee: TmsEmployee
    position_code: str | None
    active: bool
    position_title: str | None = None


def has_usable_tabn(employee: TmsEmployee) -> bool:
    """Табельный номер — общий ключ сотрудника в TMS и TruckOffice (5.9). Без него алерт назначить нельзя."""
    return employee.tabn is not None and employee.tabn.strip() != ""
