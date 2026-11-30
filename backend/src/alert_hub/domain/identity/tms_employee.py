"""Ответственный по рейсу, как его прислал TmsBridge в снимке рейса (ТЗ 5.6, 5.9; contracts/tms-events)."""

from dataclasses import dataclass
from enum import StrEnum

from alert_hub.domain.models.enums import RecipientRole


class IdentityProblem(StrEnum):
    """Почему сотрудник не может получать алерты: нет табельного номера или он дублируется (5.9)."""

    MISSING_TABN = "missing_tabn"
    DUPLICATE_TABN = "duplicate_tabn"


@dataclass(frozen=True, slots=True)
class TmsEmployee:
    """Сотрудник из снимка рейса. Контакты — персональные данные: в логи и журналы не пишутся (AGENTS 4, п. 23)."""

    role: RecipientRole
    tms_employee_id: str
    tabn: str | None
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None


def has_usable_tabn(employee: TmsEmployee) -> bool:
    """Табельный номер — общий ключ сотрудника в TMS и TruckOffice (5.9). Без него алерт назначить нельзя."""
    return employee.tabn is not None and employee.tabn.strip() != ""
