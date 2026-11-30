"""Режим обслуживания трекера (FR-16; AGENTS 4, п. 12): ремонт или консервация — молчание не контролируется.

В TMS и PFT признака нет, поэтому режим включает оператор через API с причиной и необязательным сроком.
"""

from dataclasses import dataclass
from datetime import datetime

from alert_hub.domain.models.unit import Unit


class UnknownUnitError(Exception):
    """Трекер с таким unit_id неизвестен Alert Hub (нет в реестре PFT и сообщений от него не было): ответ 404."""


class InvalidMaintenanceError(Exception):
    """Запрос режима обслуживания противоречив (срок в прошлом, срок без включения режима): ответ 400."""


@dataclass(frozen=True, slots=True)
class MaintenanceRequest:
    """Включить (enabled = True) или снять режим. until — когда режим снимется сам; None — до ручного снятия."""

    unit_id: str
    enabled: bool
    reason: str
    until: datetime | None = None


def validate_request(request: MaintenanceRequest, now: datetime) -> None:
    """Проверка до записи. Ошибка — InvalidMaintenanceError с понятной причиной."""
    if not request.reason.strip():
        raise InvalidMaintenanceError("Нужна причина изменения режима обслуживания")
    if request.until is None:
        return
    if not request.enabled:
        raise InvalidMaintenanceError("Срок until задаётся только при включении режима обслуживания")
    if request.until <= now:
        raise InvalidMaintenanceError("Срок until должен быть в будущем")


def is_in_maintenance(unit: Unit, now: datetime) -> bool:
    """True — режим включён и его срок не истёк. Истёкший срок не ждёт задачи снятия: контроль уже идёт."""
    if not unit.maintenance_mode:
        return False
    return unit.maintenance_until is None or unit.maintenance_until > now


def is_due_to_expire(unit: Unit, now: datetime) -> bool:
    """True — режим включён со сроком, и срок наступил: задача снятия может его выключить."""
    return unit.maintenance_mode and unit.maintenance_until is not None and unit.maintenance_until <= now
