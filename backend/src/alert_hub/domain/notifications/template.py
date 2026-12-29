"""Шаблоны текстов уведомлений из справочника notification_templates (FR-53, FR-11).

Подстановка намеренно простая: только поля из белого списка, без доступа к атрибутам и форматов
вида {0.__class__} — шаблон правит администратор через API, и он не должен уметь выполнять код.
"""

import string
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

TEMPLATE_FIELDS: frozenset[str] = frozenset(
    {
        "alert_title",
        "alert_type",
        "severity",
        "tms_trip_id",
        "tms_order_id",
        "unit_id",
        "compartment",
        "sensor",
        "triggered_at",
        "late_note",
        "reaction_url",
        "alert_count",
        "alert_lines",
    }
)
"""Поля, которые можно использовать в шаблоне. Персональных данных среди них нет (AGENTS 4, п. 23)."""


class TemplatePurpose(StrEnum):
    """Для чего шаблон: уведомление об алерте, тихое письмо при авто-закрытии (FR-44), сводка (п. 26)."""

    ALERT = "alert"
    SILENT_RESOLVE = "silent_resolve"
    DIGEST = "digest"


class TemplateRenderError(Exception):
    """Шаблон содержит неизвестное поле или недопустимую конструкцию."""


@dataclass(frozen=True, slots=True)
class MessageTemplate:
    """Тема (для почты) и текст. Тема у мессенджеров не используется."""

    subject: str | None
    body: str


@dataclass(frozen=True, slots=True)
class RenderedMessage:
    """Готовый текст. Он не сохраняется в журнал доставки (AGENTS 4, п. 23)."""

    subject: str
    body: str


def render_template(template: MessageTemplate, values: Mapping[str, str]) -> RenderedMessage:
    """Подставляет значения. Неизвестное поле — TemplateRenderError, отсутствующее значение — «—»."""
    subject = _render(template.subject or "", values)
    return RenderedMessage(subject=subject, body=_render(template.body, values))


def validate_template(text: str) -> None:
    """Проверяет шаблон до сохранения в справочник (AGENTS 4, п. 22). Ошибка — TemplateRenderError."""
    _render(text, {})


def _render(text: str, values: Mapping[str, str]) -> str:
    parts: list[str] = []
    try:
        parsed = list(string.Formatter().parse(text))
    except ValueError as error:
        raise TemplateRenderError(f"Шаблон не разобран: {error}") from error
    for literal, field_name, format_spec, conversion in parsed:
        parts.append(literal)
        if field_name is None:
            continue
        if field_name not in TEMPLATE_FIELDS or format_spec or conversion:
            raise TemplateRenderError(f"Недопустимое поле шаблона: {{{field_name}}}")
        parts.append(values.get(field_name) or "—")
    return "".join(parts)
