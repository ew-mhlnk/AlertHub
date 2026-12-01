"""Включить или снять режим обслуживания трекера: PUT /api/v1/units/{unit_id}/maintenance (FR-16; AGENTS 4, п. 12).

Одной транзакцией: новое состояние трекера, запись в AuditLog (кто, когда, почему) и задача снятия по сроку
в scheduled_jobs (AGENTS 3, п. 5). Открытые FR-8/FR-9 по трекеру закрывает ближайшая проверка молчания.
"""

from dataclasses import dataclass
from datetime import datetime

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import MaintenanceState, MaintenanceUnitOfWork, MaintenanceUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import JobKind, NewJob
from alert_hub.domain.journal.timeline import Actor
from alert_hub.domain.liveness.maintenance import MaintenanceRequest, UnknownUnitError, validate_request
from alert_hub.domain.models.unit import Unit

logger = structlog.get_logger(__name__)

ACTION_ENABLED = "maintenance.set"
ACTION_DISABLED = "maintenance.cleared"
ACTION_EXPIRED = "maintenance.expired"


@dataclass(frozen=True, slots=True)
class MaintenanceChange:
    """Запрос и его автор (клиент API или пользователь консоли, AGENTS 4, п. 21)."""

    request: MaintenanceRequest
    actor: Actor


class SetUnitMaintenance:
    """Меняет режим обслуживания. Ошибки: UnknownUnitError (404), InvalidMaintenanceError (400)."""

    def __init__(self, unit_of_work: MaintenanceUnitOfWorkFactory, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock

    async def execute(self, change: MaintenanceChange) -> MaintenanceState:
        """Возвращает новое состояние трекера."""
        now = self._clock.now()
        validate_request(change.request, now)
        async with self._unit_of_work() as unit_of_work:
            state = await apply_maintenance_change(unit_of_work, change, now)
            await unit_of_work.commit()
        return state


async def apply_maintenance_change(
    unit_of_work: MaintenanceUnitOfWork, change: MaintenanceChange, now: datetime
) -> MaintenanceState:
    """Шаги изменения внутри уже открытой транзакции: так же его применяет POST /events (unit.maintenance_*).

    Запрос должен быть уже проверен validate_request. Ошибка — UnknownUnitError (404).
    """
    request = change.request
    unit = await unit_of_work.maintenance.lock(request.unit_id)
    if unit is None:
        raise UnknownUnitError(f"Трекер {request.unit_id} не найден")
    state = _new_state(unit, request, now)
    await unit_of_work.maintenance.save(state)
    await _schedule_expiry(unit_of_work, state)
    action = ACTION_ENABLED if request.enabled else ACTION_DISABLED
    details = (("until", "" if request.until is None else request.until.isoformat()),)
    await unit_of_work.audit.append(AuditRecord(change.actor, action, "unit", unit.unit_id, request.reason, details))
    logger.warning("unit_maintenance_changed", unit_id=unit.unit_id, enabled=request.enabled,
                   actor_type=change.actor.type.value)  # fmt: skip
    return state


def _new_state(unit: Unit, request: MaintenanceRequest, now: datetime) -> MaintenanceState:
    # Выход из обслуживания начинает отсчёт молчания заново: дни ремонта не дают мгновенный FR-8.
    leaving = unit.maintenance_mode and not request.enabled
    return MaintenanceState(
        unit_id=unit.unit_id,
        enabled=request.enabled,
        until=request.until if request.enabled else None,
        reason=request.reason if request.enabled else None,
        monitoring_since=now if leaving else None,
    )


async def _schedule_expiry(unit_of_work: MaintenanceUnitOfWork, state: MaintenanceState) -> None:
    # Прежний срок больше не действует: отменяем его задачу и ставим новую, если срок задан.
    await unit_of_work.jobs.cancel(maintenance_expiry_key(state.unit_id))
    if state.enabled and state.until is not None:
        await unit_of_work.jobs.schedule(maintenance_expiry_job(state.unit_id, state.until))


def maintenance_expiry_key(unit_id: str) -> str:
    """dedup_key задачи снятия режима: одна на трекер."""
    return f"maintenance_expiry:{unit_id}"


def maintenance_expiry_job(unit_id: str, until: datetime) -> NewJob:
    """Задача снятия режима обслуживания в момент until."""
    arguments = {"unit_id": unit_id, "until": until.isoformat()}
    return NewJob(JobKind.MAINTENANCE_EXPIRY, until, arguments, maintenance_expiry_key(unit_id))
