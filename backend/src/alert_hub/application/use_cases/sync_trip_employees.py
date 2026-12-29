"""Ответственные по рейсу из снимка TMS: карточки сотрудников, ID в TMS и TripResponsible (ТЗ 5.9; FR-30).

Вызывается из обработки trip.* до прогона правил: первые алерты рейса уже должны найти водителя и менеджера.
Сотрудник, которого опознать не удалось (нет табельного номера или дубль), в список не попадает, а рейс
обрабатывается дальше без него.
"""

from collections.abc import Sequence

import structlog

from alert_hub.application.ports.employees import Responsible
from alert_hub.application.ports.tms import TripEventStore
from alert_hub.application.use_cases.identify_tms_employee import IdentifyTmsEmployee
from alert_hub.domain.identity.tms_employee import TmsEmployee
from alert_hub.domain.models.trip import Trip

logger = structlog.get_logger(__name__)


class SyncTripEmployees:
    """Обновляет карточки и список ответственных рейса в транзакции события рейса."""

    def __init__(self, identify: IdentifyTmsEmployee) -> None:
        self._identify = identify

    async def execute(self, store: TripEventStore, trip: Trip, employees: Sequence[TmsEmployee]) -> None:
        """Список ответственных заменяется целиком: снимок рейса — полный (AGENTS 4, п. 13)."""
        responsibles: list[Responsible] = []
        for employee in employees:
            employee_id = await self._identify.execute(store, employee, trip.tms_trip_id)
            if employee_id is not None and employee.role is not None:
                responsibles.append(Responsible(employee_id, employee.role))
        await store.trip_responsibles.replace(trip.id, _unique(responsibles))
        logger.info(
            "trip_responsibles_synced", responsibles=len(responsibles), skipped=len(employees) - len(responsibles)
        )


def _unique(responsibles: list[Responsible]) -> list[Responsible]:
    # Один и тот же сотрудник может прийти дважды (например, менеджер и водитель — одно лицо в разных ролях).
    return list(dict.fromkeys(responsibles))
