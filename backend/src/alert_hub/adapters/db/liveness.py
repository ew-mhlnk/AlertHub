"""PostgreSQL: связь с PFT (pft_link) и ступени алертов молчания (liveness_levels) — FR-7, FR-8, FR-9."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.domain.liveness.link import PftLinkState
from alert_hub.domain.liveness.thresholds import TripContext

PFT_LINK_SOURCE = "pft"

# Строку заводит миграция 0014; ON CONFLICT — на случай, если её удалили руками: проверка не должна падать.
_ENSURE_LINK = text(
    "INSERT INTO pft_link (source, watch_started_at) VALUES (:source, now()) ON CONFLICT (source) DO NOTHING"
)
_LOCK_LINK = text(
    "SELECT last_heartbeat_at, watch_started_at, silence_grace_until FROM pft_link WHERE source = :source FOR UPDATE"
)
# GREATEST: heartbeat из очереди в любом порядке не откатит время назад.
_RECORD_HEARTBEAT = text(
    "UPDATE pft_link SET last_heartbeat_at = GREATEST(COALESCE(last_heartbeat_at, :at), :at), updated_at = now() "
    "WHERE source = :source"
)
_START_WATCH = text(
    "UPDATE pft_link SET watch_started_at = :started_at, silence_grace_until = :grace_until, updated_at = now() "
    "WHERE source = :source"
)
_SET_GRACE = text("UPDATE pft_link SET silence_grace_until = :grace_until, updated_at = now() WHERE source = :source")
_LEVEL_OF = text("SELECT level FROM liveness_levels WHERE alert_id = :alert_id")
_SAVE_LEVEL = text(
    "INSERT INTO liveness_levels (alert_id, level, context) VALUES (:alert_id, :level, :context) "
    "ON CONFLICT (alert_id) DO UPDATE SET level = EXCLUDED.level, context = EXCLUDED.context, updated_at = now()"
)


class SqlPftLink:
    """Реализация PftLinkRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def lock(self) -> PftLinkState:
        """Состояние связи под блокировкой строки."""
        await self._connection.execute(_ENSURE_LINK, {"source": PFT_LINK_SOURCE})
        row = (await self._connection.execute(_LOCK_LINK, {"source": PFT_LINK_SOURCE})).one()
        return PftLinkState(row.last_heartbeat_at, row.watch_started_at, row.silence_grace_until)

    async def record_heartbeat(self, sent_at: datetime) -> None:
        """Запоминает heartbeat (только вперёд по времени)."""
        await self._connection.execute(_RECORD_HEARTBEAT, {"source": PFT_LINK_SOURCE, "at": sent_at})

    async def start_watch(self, started_at: datetime, grace_until: datetime) -> None:
        """Старт наблюдения и пауза FR-8/FR-9."""
        parameters = {"source": PFT_LINK_SOURCE, "started_at": started_at, "grace_until": grace_until}
        await self._connection.execute(_START_WATCH, parameters)

    async def set_grace(self, grace_until: datetime) -> None:
        """Пауза FR-8/FR-9 после восстановления связи."""
        await self._connection.execute(_SET_GRACE, {"source": PFT_LINK_SOURCE, "grace_until": grace_until})


class SqlLivenessLevels:
    """Реализация LivenessLevels."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def level_of(self, alert_id: UUID) -> int | None:
        """Подключённая ступень алерта или None."""
        row = (await self._connection.execute(_LEVEL_OF, {"alert_id": alert_id})).first()
        return None if row is None else int(row.level)

    async def save(self, alert_id: UUID, level: int, context: TripContext) -> None:
        """Запоминает ступень."""
        parameters = {"alert_id": alert_id, "level": level, "context": context.value}
        await self._connection.execute(_SAVE_LEVEL, parameters)
