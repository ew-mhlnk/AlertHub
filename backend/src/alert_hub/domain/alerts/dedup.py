"""Ключ дедупликации алерта и проверка «это нарушение уже давало алерт» (FR-14, FR-17; AGENTS 4, п. 1)."""

import string
from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import datetime

from alert_hub.domain.alerts.errors import InvalidDedupTemplateError
from alert_hub.domain.models.alert import Alert

TEMPLATE_SEPARATOR = "||"


@dataclass(frozen=True, slots=True)
class DedupValues:
    """Значения для шаблона. trip_id — номер рейса в TMS (tms_trip_id), а не внутренний UUID (AGENTS 4, п. 1).

    employee_id, tms_employee_id, origin_type_code — для TECH-DELIVERY и TECH-EMPLOYEE (этап 3).
    crew — «водитель/тягач/прицеп» для проверки документов без номера рейса (FR-5, FR-6, этап 6).
    point — точка TPOINTS или заказ, в котором точка не выбрана (TECH-TRIP-POINT, D-14).
    order_id — заказ TMS: просьба заполнить его не меняется, когда он выходит в рейс (D-18).
    """

    type_code: str
    trip_id: str | None = None
    unit_id: str | None = None
    compartment: int | None = None
    sensor: str | None = None
    source: str | None = None
    routing_key: str | None = None
    employee_id: str | None = None
    tms_employee_id: str | None = None
    origin_type_code: str | None = None
    crew: str | None = None
    point: str | None = None
    order_id: str | None = None

    def as_mapping(self) -> Mapping[str, str]:
        """Только заполненные значения: пустое значение делает вариант шаблона неподходящим."""
        values = {
            "type_code": self.type_code,
            "trip_id": self.trip_id,
            "unit_id": self.unit_id,
            "compartment": None if self.compartment is None else str(self.compartment),
            "sensor": self.sensor,
            "source": self.source,
            "routing_key": self.routing_key,
            "employee_id": self.employee_id,
            "tms_employee_id": self.tms_employee_id,
            "origin_type_code": self.origin_type_code,
            "crew": self.crew,
            "point": self.point,
            "order_id": self.order_id,
        }
        return {name: value for name, value in values.items() if value is not None}


DEDUP_FIELDS: frozenset[str] = frozenset(field.name for field in fields(DedupValues))
"""Поля, которые можно использовать в dedup_template."""


def validate_dedup_template(template: str) -> None:
    """Проверяет шаблон до сохранения в справочник (AGENTS 4, п. 22). Ошибка — InvalidDedupTemplateError."""
    for variant in template.split(TEMPLATE_SEPARATOR):
        pattern = variant.strip()
        if not pattern:
            raise InvalidDedupTemplateError(f"В шаблоне «{template}» есть пустой вариант")
        try:
            parsed = list(string.Formatter().parse(pattern))
        except ValueError as error:
            raise InvalidDedupTemplateError(f"Шаблон «{template}» не разобран: {error}") from error
        for _text, name, spec, conversion in parsed:
            if name is not None and (name not in DEDUP_FIELDS or spec or conversion):
                raise InvalidDedupTemplateError(f"Недопустимое поле в шаблоне «{template}»: {{{name}}}")


def render_dedup_key(template: str, values: DedupValues) -> str:
    """Заполняет первый вариант шаблона, для которого известны все значения.

    Пример: «{type_code}:trip:{trip_id} || {type_code}:unit:{unit_id}» — в рейсе ключ по рейсу,
    вне рейса по трекеру. Нет подходящего варианта — InvalidDedupTemplateError.
    """
    known = values.as_mapping()
    for variant in template.split(TEMPLATE_SEPARATOR):
        pattern = variant.strip()
        names = {name for _text, name, _spec, _conversion in string.Formatter().parse(pattern) if name}
        if names <= known.keys():
            return pattern.format_map(known)
    raise InvalidDedupTemplateError(f"Для шаблона «{template}» не хватает значений")


def is_episode_covered(latest: Alert | None, confirmed_at: datetime) -> bool:
    """True, если последний алерт с этим ключом уже покрывает нарушение, сработавшее в confirmed_at.

    Повторный прогон правил по тем же показаниям (дозапрос, trip.opened, AGENTS 4, п. 20) не должен
    создавать второй алерт на то же нарушение, даже если первый уже закрыт. Нарушение старше последнего
    алерта тоже считается покрытым: новых алертов «в прошлое» за уже разобранным не создаём.
    """
    if latest is None:
        return False
    if latest.triggered_at >= confirmed_at:
        return True
    return latest.resolved_at is None or latest.resolved_at >= confirmed_at
