"""События unit.maintenance_started / unit.maintenance_finished: режим обслуживания из внешней системы (FR-16).

Например, техслужба ставит трекер в ремонт в своей системе, и Alert Hub перестаёт ждать от него данных.
Применяется тот же шаг, что и у PUT /units/{id}/maintenance: AuditLog, задача снятия по сроку.

payload: reason (строка, необязательно — по умолчанию «событие <тип> от <источник>»),
until (только для started; UTC в формате RFC 3339, необязательно).
"""

from datetime import UTC, datetime

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.external_events import ExternalEvent, ExternalEventUnitOfWork, InvalidEventError
from alert_hub.application.use_cases.set_unit_maintenance import MaintenanceChange, apply_maintenance_change
from alert_hub.domain.journal.timeline import Actor
from alert_hub.domain.liveness.maintenance import InvalidMaintenanceError, MaintenanceRequest, validate_request

MAINTENANCE_STARTED = "unit.maintenance_started"
MAINTENANCE_FINISHED = "unit.maintenance_finished"


class UnitMaintenanceEvent:
    """Обработчик события режима обслуживания; enabled — включает (started) или снимает (finished) режим."""

    def __init__(self, enabled: bool, clock: Clock) -> None:
        self._enabled = enabled
        self._clock = clock

    async def apply(self, unit_of_work: ExternalEventUnitOfWork, event: ExternalEvent, actor: Actor) -> None:
        """Ошибки: InvalidEventError (422), UnknownUnitError (404)."""
        if event.subject_kind != "unit":
            raise InvalidEventError(f"Событие {event.type} относится к трекеру: subject.kind должен быть unit")
        request = MaintenanceRequest(event.subject_id, self._enabled, _reason(event), _until(event, self._enabled))
        now = self._clock.now()
        try:
            validate_request(request, now)
        except InvalidMaintenanceError as error:
            raise InvalidEventError(str(error)) from error
        await apply_maintenance_change(unit_of_work, MaintenanceChange(request, actor), now)


def _reason(event: ExternalEvent) -> str:
    reason = event.payload.get("reason")
    if reason is None:
        return f"Событие {event.type} от {event.source}"
    if not isinstance(reason, str) or not reason.strip():
        raise InvalidEventError("payload.reason должен быть непустой строкой")
    return reason


def _until(event: ExternalEvent, enabled: bool) -> datetime | None:
    raw_until = event.payload.get("until")
    if raw_until is None or not enabled:
        return None
    if not isinstance(raw_until, str):
        raise InvalidEventError("payload.until должен быть строкой даты и времени UTC")
    try:
        until = datetime.fromisoformat(raw_until)
    except ValueError as error:
        raise InvalidEventError("payload.until не разобрать как дату и время") from error
    if until.utcoffset() is None:
        raise InvalidEventError("payload.until без часового пояса: нужно время UTC (NFR-6)")
    return until.astimezone(UTC)
