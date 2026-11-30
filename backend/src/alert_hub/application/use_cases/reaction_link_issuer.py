"""Выпуск одноразовой ссылки реакции для уведомления (FR-33, FR-34; AGENTS 4, п. 17).

Токен — 256 бит случайности; в БД хранится только его хэш (AGENTS 3, п. 8). Ссылка сохраняется
в той же транзакции, что готовит уведомление, и коммитится до отправки: получатель не увидит «мёртвую» ссылку.
"""

from datetime import timedelta
from uuid import UUID

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.notifications import NewReactionLink, NotificationStore
from alert_hub.application.ports.tokens import TokenHasher


class ReactionLinkIssuer:
    """Выпускает ссылку вида {url_base}{token}. url_base — адрес страницы реакции консоли, например https://alerthub/r/."""

    def __init__(self, tokens: TokenHasher, clock: Clock, url_base: str) -> None:
        self._tokens = tokens
        self._clock = clock
        self._url_base = url_base

    async def issue(self, store: NotificationStore, assignment_id: UUID, ttl: timedelta) -> str:
        """Сохраняет хэш нового токена и возвращает полную ссылку для текста уведомления."""
        issued = self._tokens.issue()
        expires_at = self._clock.now() + ttl
        await store.reaction_links.add(NewReactionLink(issued.token_hash, assignment_id, expires_at))
        return f"{self._url_base}{issued.token}"
