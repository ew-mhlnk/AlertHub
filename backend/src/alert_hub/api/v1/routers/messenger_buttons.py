"""Общая часть приёма кнопок Telegram и Viber: разбор данных кнопки и текст ответа нажавшему (FR-33).

Ошибка реакции (чужое нажатие, алерт уже закрыт, недопустимый переход) не превращается в HTTP-ошибку:
мессенджер повторял бы вызов. Ответ — короткий текст нажавшему, без подробностей об алерте.
"""

import structlog

from alert_hub.adapters.channels.reaction_buttons import ANSWERS, parse_button
from alert_hub.application.use_cases.react_via_messenger import MessengerReaction, ReactViaMessenger
from alert_hub.domain.alerts.errors import (
    AlertAlreadyClosedError,
    AlertNotFoundError,
    InvalidReactionTransitionError,
    NotRecipientError,
)
from alert_hub.domain.models.enums import IdentitySystem

logger = structlog.get_logger(__name__)

REFUSALS: dict[type[Exception], str] = {
    NotRecipientError: "Эта кнопка не для вас",
    AlertAlreadyClosedError: "Алерт уже закрыт",
    AlertNotFoundError: "Алерт не найден",
    InvalidReactionTransitionError: "Эта реакция сейчас недоступна",
}


async def press_button(react: ReactViaMessenger, system: IdentitySystem, external_id: str, data: str) -> str | None:
    """Применяет нажатие и возвращает текст ответа; None — данные кнопки не наши (игнорируем)."""
    press = parse_button(data)
    if press is None:
        return None
    try:
        await react.execute(MessengerReaction(system, external_id, press.assignment_id, press.reaction))
    except tuple(REFUSALS) as error:
        logger.info("messenger_reaction_refused", system=system.value, reason=type(error).__name__)
        return REFUSALS[type(error)]
    return ANSWERS[press.reaction]
