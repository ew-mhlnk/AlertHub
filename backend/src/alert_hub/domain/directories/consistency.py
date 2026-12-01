"""Проверки справочника, которые JSON Schema не выражает: связи между полями и между записями (AGENTS 4, п. 22).

JSON Schema проверяет каждую запись отдельно (типы, диапазоны, обязательные поля). Здесь — то, что видно только
по нескольким полям или нескольким записям: резервный канал среди основных, рост порогов молчания по уровням,
порядок дат назначения. Каждая проблема — понятная администратору строка.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from itertools import pairwise
from typing import Any

from alert_hub.domain.directories.names import DirectoryName

Item = Mapping[str, Any]


def consistency_problems(name: DirectoryName, items: Sequence[Item]) -> list[str]:
    """Проблемы справочника целиком; пустой список — можно сохранять."""
    check = _CHECKS.get(name)
    return [] if check is None else check(items)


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
    # Даты приходят строками ISO 8601 в UTC, поэтому сравниваются как время, а не как текст.
    return [
        f"Запись {index}: valid_from должен быть раньше valid_to"
        for index, item in enumerate(items)
        if item.get("valid_from")
        and item.get("valid_to")
        and datetime.fromisoformat(item["valid_from"]) >= datetime.fromisoformat(item["valid_to"])
    ]


_CHECKS: dict[DirectoryName, Callable[[Sequence[Item]], list[str]]] = {
    DirectoryName.RECIPIENT_RULES: _recipient_rules,
    DirectoryName.LIVENESS_THRESHOLDS: _liveness_thresholds,
    DirectoryName.ROLE_ASSIGNMENTS: _role_assignments,
}
