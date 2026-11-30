"""Статус heartbeat PFT для /health/ready (AGENTS 4, п. 29; 9.5; FR-7).

Это информационная строка ответа: потеря связи с PFT — повод для FR-7 и оповещения дежурных, но не повод
снимать API с балансировщика — реакции на алерты должны приниматься и во время сбоя PFT.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

PFT_HEARTBEAT_CHECK = "pft_heartbeat"

# Тот же порог, что у FR-7: свежим считается heartbeat не старше pft_heartbeat_timeout_sec из справочника.
_FRESH = text(
    "SELECT link.last_heartbeat_at >= now() - make_interval(secs => CAST(parameters.value AS text)::float) "
    "AS fresh FROM pft_link AS link JOIN parameters ON parameters.key = 'pft_heartbeat_timeout_sec' "
    "WHERE link.source = 'pft'"
)


class PftHeartbeatStaleError(Exception):
    """Heartbeat PFT не приходил дольше порога FR-7 (или ещё не приходил ни разу)."""


class PftHeartbeatProbe:
    """Реализация HealthProbe: свежий ли последний heartbeat PFT."""

    name = PFT_HEARTBEAT_CHECK

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def check(self) -> None:
        """Нет свежего heartbeat — PftHeartbeatStaleError."""
        async with self._engine.connect() as connection:
            row = (await connection.execute(_FRESH)).first()
        if row is None or not row.fresh:
            raise PftHeartbeatStaleError("Нет свежего heartbeat PFT")
