"""Снятие режима обслуживания по сроку until (scheduled_jobs.kind = maintenance_expiry; FR-16; AGENTS 4, п. 12).

Срок могли продлить или режим уже сняли вручную: задача перепроверяет трекер под блокировкой и снимает режим,
только если срок действительно наступил. Действие системы пишется в AuditLog.
"""

import structlog

from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import MaintenanceState, MaintenanceUnitOfWorkFactory
from alert_hub.application.ports.scheduled_jobs import ClaimedJob, NewJob
from alert_hub.application.use_cases.set_unit_maintenance import ACTION_EXPIRED
from alert_hub.domain.journal.timeline import SYSTEM_ACTOR
from alert_hub.domain.liveness.maintenance import is_due_to_expire

logger = structlog.get_logger(__name__)


class ExpireUnitMaintenance:
    """Обработчик задачи maintenance_expiry."""

    periodic = False

    def __init__(self, unit_of_work: MaintenanceUnitOfWorkFactory, clock: Clock) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock

    async def execute(self, job: ClaimedJob) -> NewJob | None:
        """Снимает режим, если срок наступил; иначе ничего не делает (срок изменили после постановки задачи)."""
        unit_id = job.arguments["unit_id"]
        now = self._clock.now()
        async with self._unit_of_work() as unit_of_work:
            unit = await unit_of_work.maintenance.lock(unit_id)
            if unit is None or not is_due_to_expire(unit, now):
                return None
            await unit_of_work.maintenance.save(MaintenanceState(unit_id, False, None, None, monitoring_since=now))
            until = "" if unit.maintenance_until is None else unit.maintenance_until.isoformat()
            record = AuditRecord(SYSTEM_ACTOR, ACTION_EXPIRED, "unit", unit_id, "Срок режима обслуживания истёк",
                                 (("until", until),))  # fmt: skip
            await unit_of_work.audit.append(record)
            await unit_of_work.commit()
        logger.warning("unit_maintenance_expired", unit_id=unit_id)
        return None
