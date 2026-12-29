"""Автор запроса по одноразовой ссылке: владелец ключа Idempotency-Key (ТЗ 7.2; NFR-2; AGENTS 4, пп. 17, 25).

У страницы /r/{token} нет ни ключа API, ни входа в консоль, поэтому ключи идемпотентности принадлежат самой ссылке.
Использованная ссылка тоже подходит: повтор после потерянного ответа приходит именно по ней.
"""

from alert_hub.application.ports.notifications import NotificationUnitOfWorkFactory
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.domain.alerts.errors import AlertNotFoundError


class IdentifyReactionLink:
    """Проверяет, что ссылка выдавалась, и возвращает устойчивый ключ её владельца."""

    def __init__(self, unit_of_work: NotificationUnitOfWorkFactory, tokens: TokenHasher) -> None:
        self._unit_of_work = unit_of_work
        self._tokens = tokens

    async def execute(self, token: str) -> str:
        """Ключ вида reaction_link:<хэш токена>. Ошибка: AlertNotFoundError (404).

        Выдуманный токен отсекается до записи ключа: иначе аноним заполнял бы таблицу idempotency_keys.
        """
        token_hash = self._tokens.hash(token)
        async with self._unit_of_work() as store:
            if await store.reaction_links.find(token_hash) is None:
                raise AlertNotFoundError("Ссылка не найдена")
        return f"reaction_link:{token_hash}"
