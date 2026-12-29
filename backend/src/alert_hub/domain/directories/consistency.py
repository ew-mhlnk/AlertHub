"""Проверки справочника, которые JSON Schema не выражает: связи между полями и между записями (AGENTS 4, п. 22).

JSON Schema проверяет каждую запись отдельно (типы, диапазоны, обязательные поля). Здесь — то, что видно только
по нескольким полям или нескольким записям: резервный канал среди основных, рост порогов молчания по уровням,
порядок дат назначения, — и содержимое полей со своим синтаксисом: шаблоны текстов, ключ дедупликации, график
дежурств. Без этой проверки ошибка нашлась бы только при отправке или срабатывании правила.
Каждая проблема — понятная администратору строка.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from itertools import pairwise
from typing import Any

from alert_hub.domain.alerts.dedup import validate_dedup_template
from alert_hub.domain.alerts.errors import InvalidDedupTemplateError
from alert_hub.domain.directories.names import DirectoryName
from alert_hub.domain.directories.unchecked_documents import (
    UNCHECKED_TYPES_KEY,
    UncheckedDocumentsError,
    parse_unchecked_documents,
)
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.duty_schedule import DutyScheduleError, parse_duty_schedule
from alert_hub.domain.notifications.recipient_rule import TRIP_ROLES
from alert_hub.domain.notifications.template import TemplateRenderError, validate_template

Item = Mapping[str, Any]

WORKING_HOURS_KEY = "working_hours"
"""Параметр с рабочими часами офиса: формат тот же, что у графика дежурств (D-20)."""


def consistency_problems(name: DirectoryName, items: Sequence[Item]) -> list[str]:
    """Проблемы справочника целиком; пустой список — можно сохранять."""
    check = _CHECKS.get(name)
    return [] if check is None else check(items)


def _alert_types(items: Sequence[Item]) -> list[str]:
    problems: list[str] = []
    for index, item in enumerate(items):
        try:
            validate_dedup_template(item["dedup_template"])
        except InvalidDedupTemplateError as error:
            problems.append(f"Запись {index} ({item['code']}), dedup_template: {error}")
    return problems


def _notification_templates(items: Sequence[Item]) -> list[str]:
    problems: list[str] = []
    for index, item in enumerate(items):
        for field in ("subject", "body"):
            try:
                validate_template(item.get(field) or "")
            except TemplateRenderError as error:
                problems.append(f"Запись {index}, {field}: {error}")
    return problems


def _recipient_roles(items: Sequence[Item]) -> list[str]:
    """Коды ролей, на которые опирается код, удалять нельзя; роли рейса определяет TMS, а не должность (D-16)."""
    codes = {item["code"] for item in items}
    required = sorted({*TRIP_ROLES, RecipientRole.ADMIN} - codes)
    problems = [f"Роль {code} обязательна" for code in required]
    problems += [
        f"Роль {item['code']} берётся из рейса или заказа: должности ей не задаются"
        for item in items
        if item["code"] in TRIP_ROLES and item.get("position_codes")
    ]
    return problems


def urgent_problems(alert_types: Sequence[Item], rules: Sequence[Item]) -> list[str]:
    """Срочный тип с одним личным кабинетом: пока человек не откроет страницу, он ничего не узнает (D-17)."""
    urgent = {item["code"] for item in alert_types if item.get("urgent")}
    return [
        f"{rule['alert_type_code']}, уровень {rule['level']}: для срочного алерта кроме кабинета нужен ещё один "
        "основной канал, а резервным кабинет быть не может"
        for rule in rules
        if rule["alert_type_code"] in urgent
        # Резерв не спасает: кабинет «доставляет» всегда, и до резервного канала дело не дойдёт.
        and (set(rule["channels"]) == {Channel.CABINET} or rule.get("fallback_channel") == Channel.CABINET)
    ]


def _recipient_rules(items: Sequence[Item]) -> list[str]:
    return [
        f"Запись {index}: резервный канал {item['fallback_channel']} уже есть среди основных каналов"
        for index, item in enumerate(items)
        if item.get("fallback_channel") is not None and item["fallback_channel"] in item["channels"]
    ]


def _liveness_thresholds(items: Sequence[Item]) -> list[str]:
    # Следующий уровень эскалации молчания наступает позже предыдущего (ТЗ 10.1).
    problems: list[str] = []
    groups: dict[tuple[str, str], list[Item]] = {}
    for item in items:
        groups.setdefault((item["subject"], item["context"]), []).append(item)
    for (subject, context), group in groups.items():
        ordered = sorted(group, key=lambda item: int(item["level"]))
        for lower, higher in pairwise(ordered):
            if int(higher["silence_sec"]) <= int(lower["silence_sec"]):
                problems.append(
                    f"{subject}/{context}: порог уровня {higher['level']} должен быть больше порога уровня "
                    f"{lower['level']}"
                )
    return problems


def _role_assignments(items: Sequence[Item]) -> list[str]:
    from_trip = [
        f"Запись {index}: роль {item['role']} берётся из рейса или заказа, назначать её нельзя"
        for index, item in enumerate(items)
        if item["role"] in TRIP_ROLES
    ]
    return [*from_trip, *_assignment_dates(items), *_duty_schedules(items)]


def _duty_schedules(items: Sequence[Item]) -> list[str]:
    problems: list[str] = []
    for index, item in enumerate(items):
        schedule = item.get("duty_schedule")
        if schedule is None:
            continue
        try:
            parse_duty_schedule(schedule)
        except DutyScheduleError as error:
            problems.append(f"Запись {index}, duty_schedule: {error}")
    return problems


def _parameters(items: Sequence[Item]) -> list[str]:
    values = {item["key"]: item["value"] for item in items}
    problems: list[str] = []
    try:
        if WORKING_HOURS_KEY in values:
            hours = values[WORKING_HOURS_KEY]
            parse_duty_schedule(hours if isinstance(hours, Mapping) else {})
    except DutyScheduleError as error:
        problems.append(f"{WORKING_HOURS_KEY}: {error}")
    try:
        if UNCHECKED_TYPES_KEY in values:
            parse_unchecked_documents(values[UNCHECKED_TYPES_KEY])
    except UncheckedDocumentsError as error:
        problems.append(f"{UNCHECKED_TYPES_KEY}: {error}")
    return problems


def _assignment_dates(items: Sequence[Item]) -> list[str]:
    # Даты приходят строками ISO 8601 в UTC, поэтому сравниваются как время, а не как текст.
    return [
        f"Запись {index}: valid_from должен быть раньше valid_to"
        for index, item in enumerate(items)
        if item.get("valid_from")
        and item.get("valid_to")
        and datetime.fromisoformat(item["valid_from"]) >= datetime.fromisoformat(item["valid_to"])
    ]


_CHECKS: dict[DirectoryName, Callable[[Sequence[Item]], list[str]]] = {
    DirectoryName.ALERT_TYPES: _alert_types,
    DirectoryName.NOTIFICATION_TEMPLATES: _notification_templates,
    DirectoryName.RECIPIENT_ROLES: _recipient_roles,
    DirectoryName.RECIPIENT_RULES: _recipient_rules,
    DirectoryName.LIVENESS_THRESHOLDS: _liveness_thresholds,
    DirectoryName.ROLE_ASSIGNMENTS: _role_assignments,
    DirectoryName.PARAMETERS: _parameters,
}
