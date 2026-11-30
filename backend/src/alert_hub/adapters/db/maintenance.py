"""PostgreSQL: режим обслуживания трекера (FR-16; AGENTS 4, п. 12)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.liveness import MaintenanceState
from alert_hub.domain.models.unit import Unit

_LOCK = text(
    "SELECT unit_id, plate, tms_trailer_id, maintenance_mode, maintenance_until FROM units "
    "WHERE unit_id = :unit_id FOR UPDATE"
)
# monitoring_since меняется только при выходе из обслуживания: COALESCE оставляет прежнее значение.
_SAVE = text(
    "UPDATE units SET maintenance_mode = :enabled, maintenance_until = :until, maintenance_reason = :reason, "
    "monitoring_since = COALESCE(CAST(:monitoring_since AS timestamptz), monitoring_since) WHERE unit_id = :unit_id"
)


class SqlMaintenance:
    """Реализация MaintenanceRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def lock(self, unit_id: str) -> Unit | None:
        """Трекер под блокировкой или None."""
        row = (await self._connection.execute(_LOCK, {"unit_id": unit_id})).first()
        if row is None:
            return None
        return Unit(row.unit_id, row.plate, row.tms_trailer_id, row.maintenance_mode, row.maintenance_until)

    async def save(self, state: MaintenanceState) -> None:
        """Сохраняет режим обслуживания."""
        parameters = {
            "unit_id": state.unit_id,
            "enabled": state.enabled,
            "until": state.until,
            "reason": state.reason,
            "monitoring_since": state.monitoring_since,
        }
        await self._connection.execute(_SAVE, parameters)
