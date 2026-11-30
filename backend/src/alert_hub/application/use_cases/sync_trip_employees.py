"""Ответственные по рейсу из снимка TMS: карточки сотрудников, ID в TMS и TripResponsible (ТЗ 5.9; FR-30).

Вызывается из обработки trip.* до прогона правил: первые алерты рейса уже должны найти водителя и менеджера.
Сотрудник без табельного номера или с дублем номера алерт получить не может — открывается TECH-EMPLOYEE
администратору (5.9; AGENTS 4, п. 1), а рейс обрабатывается дальше без него.
"""

from collections.abc import Sequence
from uuid import UUID

import structlog

from alert_hub.application.ports.employees import EmployeeCard, Responsible
from alert_hub.application.ports.tms import TripEventStore
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.alerts.technical_types import TECH_EMPLOYEE
from alert_hub.domain.identity.tms_employee import IdentityProblem, TmsEmployee, has_usable_tabn
from alert_hub.domain.models.enums import IdentitySystem
from alert_hub.domain.models.trip import Trip

logger = structlog.get_logger(__name__)


class SyncTripEmployees:
    """Обновляет карточки и список ответственных рейса в транзакции события рейса."""

    def __init__(self, tokens: TokenHasher, technical_alerts: RaiseTechnicalAlert) -> None:
        self._tokens = tokens
        self._technical_alerts = technical_alerts

    async def execute(self, store: TripEventStore, trip: Trip, employees: Sequence[TmsEmployee]) -> None:
        """Список ответственных заменяется целиком: снимок рейса — полный (AGENTS 4, п. 13)."""
        responsibles: list[Responsible] = []
        for employee in employees:
            employee_id = await self._identify(store, trip, employee)
            if employee_id is not None:
                responsibles.append(Responsible(employee_id, employee.role))
        await store.trip_responsibles.replace(trip.id, _unique(responsibles))
        logger.info(
            "trip_responsibles_synced", responsibles=len(responsibles), skipped=len(employees) - len(responsibles)
        )

    async def _identify(self, store: TripEventStore, trip: Trip, employee: TmsEmployee) -> UUID | None:
        if employee.tabn is None or not has_usable_tabn(employee):
            await self._report(store, trip, employee, IdentityProblem.MISSING_TABN)
            return None
        tabn = employee.tabn.strip()
        card = EmployeeCard(self._tokens.hash(tabn), tabn, employee.full_name, employee.email, employee.phone)
        employee_id = await store.employees.upsert_card(card)
        owner = await store.employees.link_identity(employee_id, IdentitySystem.TMS, employee.tms_employee_id)
        tms_ids = await store.employees.external_ids(employee_id, IdentitySystem.TMS)
        # Дубль: под одним табельным номером несколько TSOTR.ID, или этот TSOTR.ID уже у другого номера.
        if owner != employee_id or len(set(tms_ids)) > 1:
            await self._report(store, trip, employee, IdentityProblem.DUPLICATE_TABN)
            return None
        await self._technical_alerts.resolve(store, _values(employee), "identity_fixed")
        return employee_id

    async def _report(self, store: TripEventStore, trip: Trip, employee: TmsEmployee, problem: IdentityProblem) -> None:
        # В журнал — только ID в TMS и роль: ФИО и контакты в журналы не пишутся (AGENTS 4, п. 23).
        details = (("problem", problem.value), ("role", employee.role.value), ("tms_trip_id", trip.tms_trip_id))
        await self._technical_alerts.execute(store, TechnicalIssue(_values(employee), details, record_repeat=False))
        logger.warning("trip_employee_unusable", problem=problem.value, tms_employee_id=employee.tms_employee_id)


def _values(employee: TmsEmployee) -> DedupValues:
    return DedupValues(TECH_EMPLOYEE, tms_employee_id=employee.tms_employee_id)


def _unique(responsibles: list[Responsible]) -> list[Responsible]:
    # Один и тот же сотрудник может прийти дважды (например, менеджер и водитель — одно лицо в разных ролях).
    return list(dict.fromkeys(responsibles))
