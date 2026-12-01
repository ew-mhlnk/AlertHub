"""PostgreSQL: трекеры PFT и их счётчики seq (ТЗ 5.1, 5.4, 6.1; AGENTS 4, пп. 3, 19)."""

from collections.abc import Mapping

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.domain.models.unit import Unit, UnitSequence

_GET_UNIT = text(
    "SELECT unit_id, plate, tms_trailer_id, maintenance_mode, maintenance_until FROM units WHERE unit_id = :unit_id"
)
_ENSURE_UNIT = text("INSERT INTO units (unit_id) VALUES (:unit_id) ON CONFLICT (unit_id) DO NOTHING")
_LOCK_UNIT = text("SELECT unit_id FROM units WHERE unit_id = :unit_id FOR UPDATE")
_GET_SEQUENCE = text("SELECT epoch, last_seq, last_recorded_at FROM unit_sequences WHERE unit_id = :unit_id")
_LAST_SEQS = text("SELECT unit_id, last_seq FROM unit_sequences")
_SAVE_SEQUENCE = text(
    "INSERT INTO unit_sequences (unit_id, epoch, last_seq, last_recorded_at) "
    "VALUES (:unit_id, :epoch, :last_seq, :last_recorded_at) "
    "ON CONFLICT (unit_id) DO UPDATE SET epoch = EXCLUDED.epoch, last_seq = EXCLUDED.last_seq, "
    "last_recorded_at = EXCLUDED.last_recorded_at, updated_at = now()"
)
# Сначала явное сопоставление TPRICEP.KPRIC → трекер, затем госномер прицепа из реестра PFT (5.6).
_FIND_BY_TRAILER = text(
    "SELECT unit_id, 0 AS priority FROM units WHERE tms_trailer_id = :tms_trailer_id UNION ALL "
    "SELECT unit_id, 1 AS priority FROM units WHERE CAST(:plate AS text) IS NOT NULL AND plate = :plate "
    "ORDER BY priority, unit_id LIMIT 1"
)
# xmax = 0 у только что вставленной строки: так одним запросом узнаём, новый ли трекер.
_REGISTER_UNIT = text(
    "INSERT INTO units (unit_id, plate) VALUES (:unit_id, :plate) "
    "ON CONFLICT (unit_id) DO UPDATE SET plate = EXCLUDED.plate WHERE units.plate IS DISTINCT FROM EXCLUDED.plate "
    "RETURNING (xmax = 0) AS inserted"
)


class SqlUnits:
    """Реализация UnitRepository."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def get(self, unit_id: str) -> Unit | None:
        """Трекер или None."""
        row = (await self._connection.execute(_GET_UNIT, {"unit_id": unit_id})).first()
        if row is None:
            return None
        return Unit(
            unit_id=row.unit_id,
            plate=row.plate,
            tms_trailer_id=row.tms_trailer_id,
            maintenance_mode=row.maintenance_mode,
            maintenance_until=row.maintenance_until,
        )

    async def lock(self, unit_id: str) -> None:
        """Заводит трекер при первом сообщении и блокирует его строку (AGENTS 9.2)."""
        await self._connection.execute(_ENSURE_UNIT, {"unit_id": unit_id})
        await self._connection.execute(_LOCK_UNIT, {"unit_id": unit_id})

    async def get_sequence(self, unit_id: str) -> UnitSequence | None:
        """Счётчик seq или None."""
        row = (await self._connection.execute(_GET_SEQUENCE, {"unit_id": unit_id})).first()
        if row is None:
            return None
        return UnitSequence(unit_id, epoch=row.epoch, last_seq=row.last_seq, last_recorded_at=row.last_recorded_at)

    async def known_last_seqs(self) -> Mapping[str, int]:
        """last_seq всех трекеров одним запросом (сверка на 5 000 трекеров, NFR-3)."""
        rows = (await self._connection.execute(_LAST_SEQS)).all()
        return {row.unit_id: row.last_seq for row in rows}

    async def save_sequence(self, sequence: UnitSequence) -> None:
        """Сохраняет счётчик (вставка или обновление)."""
        await self._connection.execute(
            _SAVE_SEQUENCE,
            {
                "unit_id": sequence.unit_id,
                "epoch": sequence.epoch,
                "last_seq": sequence.last_seq,
                "last_recorded_at": sequence.last_recorded_at,
            },
        )

    async def find_by_trailer(self, tms_trailer_id: str, plate: str | None) -> str | None:
        """Трекер прицепа или None, если прицеп ещё не сопоставлен."""
        parameters = {"tms_trailer_id": tms_trailer_id, "plate": plate}
        row = (await self._connection.execute(_FIND_BY_TRAILER, parameters)).first()
        return None if row is None else str(row.unit_id)

    async def register(self, unit_id: str, plate: str | None) -> bool:
        """Добавляет трекер из реестра PFT или обновляет госномер. True — трекер новый."""
        row = (await self._connection.execute(_REGISTER_UNIT, {"unit_id": unit_id, "plate": plate})).first()
        return row is not None and bool(row.inserted)
