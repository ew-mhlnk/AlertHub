"""employee.updated: сотрудник TMS получает карточку, должность и признак «работает» (D-15)."""

import structlog

from alert_hub.application.ports.employees import Employment
from alert_hub.application.use_cases.identify_tms_employee import EmployeeStore, IdentifyTmsEmployee
from alert_hub.domain.identity.tms_employee import EmployeeEvent
from alert_hub.domain.models.enums import IdentitySystem

logger = structlog.get_logger(__name__)


class ApplyEmployee:
    """Обновляет сотрудника. Так в Alert Hub попадают те, кто в рейсах не участвует: техник, бухгалтер."""

    def __init__(self, identify: IdentifyTmsEmployee) -> None:
        self._identify = identify

    async def execute(self, store: EmployeeStore, event: EmployeeEvent) -> None:
        """Событие старше сохранённого пропускается: порядок доставки не важен (AGENTS 4, п. 13)."""
        tms_id = event.employee.tms_employee_id
        known = await store.employees.find_by_external_id(IdentitySystem.TMS, tms_id)
        if known is not None and known.tms_version is not None and known.tms_version >= event.snapshot_version:
            logger.info("employee_event_outdated", tms_employee_id=tms_id)
            return
        if event.active:
            employee_id = await self._identify.execute(store, event.employee)
        else:
            # Уволенный: карточку не трогаем, только выключаем. Просить исправить его табельный номер незачем.
            await self._identify.settle(store, tms_id)
            employee_id = None if known is None else known.id
        if employee_id is None:
            return
        employment = Employment(event.position_code, event.active, event.snapshot_version, event.position_title)
        await store.employees.save_employment(employee_id, employment)
        logger.info("employee_saved", employee_id=str(employee_id), active=event.active)
