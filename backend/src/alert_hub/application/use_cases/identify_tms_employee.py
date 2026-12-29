"""Сотрудник TMS → карточка Alert Hub: по табельному номеру, без дублей (ТЗ 5.9; AGENTS 4, п. 1).

Сотрудник без табельного номера или с дублем номера алерт получить не может — открывается TECH-EMPLOYEE
администратору. Номер остаётся за тем TSOTR.ID, который пришёл с ним первым: дубль не меняет его карточку и
не привязывается к ней. Если верный ID — второй, администратор отвязывает первый в консоли, и следующее
событие привяжет верный.
"""

from typing import Protocol
from uuid import UUID

import structlog

from alert_hub.application.ports.employees import EmployeeCard, EmployeeRepository
from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, Resolving, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.technical_types import TECH_EMPLOYEE
from alert_hub.domain.identity.tms_employee import IdentityProblem, TmsEmployee, has_usable_tabn
from alert_hub.domain.models.enums import IdentitySystem

logger = structlog.get_logger(__name__)


class EmployeeStore(TechnicalAlertStore, Protocol):
    """Карточки сотрудников и технические алерты в одной транзакции."""

    @property
    def employees(self) -> EmployeeRepository:
        """Карточки сотрудников."""
        ...


class IdentifyTmsEmployee:
    """Создаёт или обновляет карточку и связывает её с ID сотрудника в TMS."""

    def __init__(self, tokens: TokenHasher, technical_alerts: RaiseTechnicalAlert) -> None:
        self._tokens = tokens
        self._technical_alerts = technical_alerts

    async def execute(self, store: EmployeeStore, employee: TmsEmployee, tms_trip_id: str | None = None) -> UUID | None:
        """id сотрудника Alert Hub или None, если табельного номера нет или он занят другим."""
        if employee.tabn is None or not has_usable_tabn(employee):
            await self._report(store, employee, tms_trip_id, IdentityProblem.MISSING_TABN)
            return None
        tabn = employee.tabn.strip()
        card = EmployeeCard(self._tokens.hash(tabn), tabn, employee.full_name, employee.email, employee.phone)
        # Проверка — до записи: дубль не должен менять ФИО и контакты того, кому номер уже принадлежит.
        if await self._is_duplicate(store, card.tabn_hash, employee.tms_employee_id):
            await self._report(store, employee, tms_trip_id, IdentityProblem.DUPLICATE_TABN)
            return None
        employee_id = await store.employees.upsert_card(card)
        owner = await store.employees.link_identity(employee_id, IdentitySystem.TMS, employee.tms_employee_id)
        if owner != employee_id:  # этот TSOTR.ID в тот же момент привязала другая транзакция
            await self._report(store, employee, tms_trip_id, IdentityProblem.DUPLICATE_TABN)
            return None
        await self.settle(store, employee.tms_employee_id)
        return employee_id

    async def settle(self, store: EmployeeStore, tms_employee_id: str) -> None:
        """Закрывает TECH-EMPLOYEE: номер исправили или сотрудник уволен, и номер ему больше не нужен."""
        values = DedupValues(TECH_EMPLOYEE, tms_employee_id=tms_employee_id)
        await self._technical_alerts.resolve(store, values, Resolving("identity_fixed"))

    async def _is_duplicate(self, store: EmployeeStore, tabn_hash: str, tms_employee_id: str) -> bool:
        # Дубль: под этим табельным номером уже другой TSOTR.ID, или этот TSOTR.ID уже у другого номера.
        holder = await store.employees.find_by_tabn(tabn_hash)
        if holder is not None:
            tms_ids = await store.employees.external_ids(holder.id, IdentitySystem.TMS)
            if set(tms_ids) - {tms_employee_id}:
                return True
        owner = await store.employees.find_by_external_id(IdentitySystem.TMS, tms_employee_id)
        return owner is not None and (holder is None or owner.id != holder.id)

    async def _report(
        self, store: EmployeeStore, employee: TmsEmployee, tms_trip_id: str | None, problem: IdentityProblem
    ) -> None:
        # В журнал — только ID в TMS и роль: ФИО и контакты в журналы не пишутся (AGENTS 4, п. 23).
        known = {"role": employee.role, "tms_trip_id": tms_trip_id}
        details = (("problem", problem.value), *((name, str(value)) for name, value in known.items() if value))
        await self._technical_alerts.execute(store, TechnicalIssue(_values(employee), details, record_repeat=False))
        logger.warning("tms_employee_unusable", problem=problem.value, tms_employee_id=employee.tms_employee_id)


def _values(employee: TmsEmployee) -> DedupValues:
    return DedupValues(TECH_EMPLOYEE, tms_employee_id=employee.tms_employee_id)
