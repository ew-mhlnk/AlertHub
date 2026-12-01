"""PostgreSQL: справочники, их ревизии и история DirectoryRevision (FR-11; AGENTS 4, п. 22).

Нарушение ограничения БД при вставке (нет такого сотрудника или типа алерта, повтор ключа) — ошибка содержимого
(422); при удалении — запись ещё нужна алертам или другому справочнику (409).
"""

import json
from collections.abc import Sequence
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.directory_tables import DIRECTORY_TABLES, DirectoryTable, Missing
from alert_hub.application.ports.directories import (
    DirectoryHead,
    DirectoryInUseError,
    DirectoryItem,
    DirectoryRevisionRecord,
    InvalidDirectoryError,
)
from alert_hub.domain.directories.names import DirectoryName

_HEADS = text("SELECT directory, revision, changed_at FROM directory_heads")
_HEAD = text("SELECT directory, revision, changed_at FROM directory_heads WHERE directory = :name")
_LOCK_HEAD = text("SELECT directory, revision, changed_at FROM directory_heads WHERE directory = :name FOR UPDATE")
_APPEND_REVISION = text(
    "INSERT INTO directory_revisions (id, directory, revision, actor_type, actor_id, reason, before, after) VALUES "
    "(gen_random_uuid(), :name, :revision, :actor_type, :actor_id, :reason, CAST(:before AS jsonb), "
    "CAST(:after AS jsonb))"
)
_BUMP_HEAD = text(
    "UPDATE directory_heads SET revision = :revision, changed_at = now() WHERE directory = :name "
    "RETURNING directory, revision, changed_at"
)


class SqlDirectories:
    """Реализация DirectoryStore в транзакции админ-действия."""

    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def heads(self) -> Sequence[DirectoryHead]:
        """Ревизии всех справочников (строки заводит миграция)."""
        rows = await self._connection.execute(_HEADS)
        return [_head(row) for row in rows if row.directory in DirectoryName.__members__.values()]

    async def head(self, name: DirectoryName, lock: bool = False) -> DirectoryHead:
        """Ревизия справочника; строка есть всегда — её заводит миграция."""
        row = (await self._connection.execute(_LOCK_HEAD if lock else _HEAD, {"name": name.value})).one()
        return _head(row)

    async def items(self, name: DirectoryName) -> Sequence[DirectoryItem]:
        """Записи как JSON-объекты."""
        rows = await self._connection.execute(text(DIRECTORY_TABLES[name].select_sql()))
        return [json.loads(row.item) if isinstance(row.item, str) else dict(row.item) for row in rows]

    async def replace(self, name: DirectoryName, items: Sequence[DirectoryItem]) -> None:
        """Сначала решает судьбу отсутствующих записей, затем вставляет или обновляет новые."""
        table = DIRECTORY_TABLES[name]
        keys = [] if table.key is None else [str(item[table.key]) for item in items]
        await self._apply_missing(table, keys)
        try:
            await self._connection.execute(text(table.insert_sql()), {"items": _dumps(list(items))})
        except DBAPIError as error:
            raise InvalidDirectoryError("Записи нарушают ограничение БД", [_reason(error)]) from error

    async def record_revision(self, record: DirectoryRevisionRecord) -> DirectoryHead:
        """DirectoryRevision и новая ревизия — в той же транзакции, что и замена."""
        await self._connection.execute(
            _APPEND_REVISION,
            {
                "name": record.name.value,
                "revision": record.revision,
                "actor_type": record.actor.type.value,
                "actor_id": record.actor.id or record.actor.type.value,
                "reason": record.reason,
                "before": _dumps({"items": list(record.before)}),
                "after": _dumps({"items": list(record.after)}),
            },
        )
        row = await self._connection.execute(_BUMP_HEAD, {"name": record.name.value, "revision": record.revision})
        return _head(row.one())

    async def _apply_missing(self, table: DirectoryTable, keys: list[str]) -> None:
        try:
            result = await self._connection.execute(text(table.missing_sql()), {"keys": keys})
        except DBAPIError as error:
            raise DirectoryInUseError(f"Удаляемая запись ещё используется: {_reason(error)}") from error
        if table.missing is Missing.FORBID:
            kept = [str(row[0]) for row in result]
            if kept:
                raise InvalidDirectoryError("Записи этого справочника удалять нельзя", [f"Нет ключей: {kept}"])


def _head(row: Any) -> DirectoryHead:
    return DirectoryHead(DirectoryName(row.directory), row.revision, row.changed_at)


def _dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _reason(error: DBAPIError) -> str:
    """Первая строка сообщения PostgreSQL: какое ограничение нарушено (без данных запроса)."""
    first_line = str(error.orig).splitlines()[0] if error.orig is not None else "ошибка БД"
    return first_line.split(">: ", 1)[-1]  # без имени класса драйвера: "<class '...'>: текст"
