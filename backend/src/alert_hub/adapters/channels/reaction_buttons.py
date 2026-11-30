"""Кнопки реакций в мессенджерах: подписи и формат данных кнопки (FR-33; AGENTS 4, п. 17).

Данные кнопки — «r:<реакция>:<id назначения>» (до 64 байт, лимит Telegram). Подделать нажатие за
другого нельзя: при приёме нажавший сверяется с получателем назначения по ExternalIdentity.
"""

from dataclasses import dataclass
from uuid import UUID

from alert_hub.domain.alerts.statuses import Reaction

PREFIX = "r"
LABELS: dict[Reaction, str] = {
    Reaction.ACKNOWLEDGED: "Принял",
    Reaction.IN_PROGRESS: "В работе",
    Reaction.RESOLVED: "Решено",
    Reaction.REJECTED: "Отклонить",
    Reaction.HELP_REQUESTED: "Нужна помощь",
}
"""Кнопки, которые можно показать в мессенджере. reassigned требует выбрать нового получателя — только API."""

ANSWERS: dict[Reaction, str] = {
    Reaction.ACKNOWLEDGED: "Принято, спасибо",
    Reaction.IN_PROGRESS: "Отмечено: в работе",
    Reaction.RESOLVED: "Отмечено: решено",
    Reaction.REJECTED: "Отклонено",
    Reaction.HELP_REQUESTED: "Запрос помощи передан",
}


@dataclass(frozen=True, slots=True)
class ButtonPress:
    """Разобранное нажатие кнопки."""

    reaction: Reaction
    assignment_id: UUID


def button_data(reaction: Reaction, assignment_id: UUID) -> str:
    """Данные кнопки для callback_data (Telegram) или ActionBody (Viber)."""
    return f"{PREFIX}:{reaction.value}:{assignment_id}"


def buttons_for(reactions: tuple[Reaction, ...], assignment_id: UUID) -> list[tuple[str, str]]:
    """Подпись и данные кнопок в порядке реакций; реакции без кнопки пропускаются."""
    return [(LABELS[reaction], button_data(reaction, assignment_id)) for reaction in reactions if reaction in LABELS]


def parse_button(data: str) -> ButtonPress | None:
    """Нажатие или None, если данные не наши или повреждены (такое нажатие просто игнорируется)."""
    parts = data.split(":")
    if len(parts) != 3 or parts[0] != PREFIX:
        return None
    try:
        reaction = Reaction(parts[1])
        assignment_id = UUID(parts[2])
    except ValueError:
        return None
    if reaction not in LABELS:
        return None
    return ButtonPress(reaction, assignment_id)
