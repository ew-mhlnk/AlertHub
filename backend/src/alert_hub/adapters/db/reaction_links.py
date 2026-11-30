"""PostgreSQL: одноразовые ссылки реакции — в БД только хэш токена (FR-34; AGENTS 3, п. 8; 4, п. 17; 9.2)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.application.ports.notifications import NewReactionLink, StoredReactionLink

_ADD = text(
    "INSERT INTO reaction_links (token_hash, assignment_id, expires_at) VALUES (:token_hash, :assignment_id, "
    ":expires_at)"
)
_FIND = text("SELECT assignment_id, expires_at, used_at FROM reaction_links WHERE token_hash = :token_hash")
# Одна команда: две одновременные реакции по одной ссылке не пройдут обе (AGENTS 9.2).
_CONSUME = text(
    "UPDATE reaction_links SET used_at = :now WHERE token_hash = :token_hash AND used_at IS NULL "
    "AND expires_at > :now RETURNING assignment_id"
)


class SqlReactionLinks:
    """Реализация ReactionLinkStore."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, link: NewReactionLink) -> None:
        """Сохраняет хэш нового токена."""
        parameters = {"token_hash": link.token_hash, "assignment_id": link.assignment_id, "expires_at": link.expires_at}
        await self._connection.execute(_ADD, parameters)

    async def find(self, token_hash: str) -> StoredReactionLink | None:
        """Ссылка без изменения."""
        row = (await self._connection.execute(_FIND, {"token_hash": token_hash})).first()
        return None if row is None else StoredReactionLink(row.assignment_id, row.expires_at, row.used_at)

    async def consume(self, token_hash: str, now: datetime) -> UUID | None:
        """Тратит ссылку и возвращает назначение; None — нет, истекла или уже использована."""
        row = (await self._connection.execute(_CONSUME, {"token_hash": token_hash, "now": now})).first()
        return None if row is None else row.assignment_id
