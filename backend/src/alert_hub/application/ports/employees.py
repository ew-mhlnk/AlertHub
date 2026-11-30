"""Порт поиска сотрудников (ТЗ 5.9, 7.3)."""

from typing import Protocol
from uuid import UUID

from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.models.enums import IdentitySystem


class EmployeeRepository(Protocol):
    """Карточки сотрудников и их внешние ID."""

    async def find_by_external_id(self, system: IdentitySystem, external_id: str) -> Employee | None:
        """Ищет сотрудника по ID во внешней системе (employee_ref в API)."""
        ...

    async def get(self, employee_id: UUID) -> Employee | None:
        """Ищет сотрудника по внутреннему ID."""
        ...
