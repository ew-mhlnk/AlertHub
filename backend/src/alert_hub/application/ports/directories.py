"""Порты справочников: чтение, замена с проверкой ревизии и история изменений (FR-11; AGENTS 4, п. 22).

Замена идёт в одной транзакции: строка directory_heads блокируется, ревизия сверяется с If-Match, записи
заменяются, а DirectoryRevision (before/after) пишется вместе с новой ревизией.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from alert_hub.domain.directories.names import DirectoryName
from alert_hub.domain.journal.timeline import Actor

DirectoryItem = Mapping[str, Any]
"""Запись справочника в виде JSON-объекта; формат задаёт JSON Schema справочника."""


@dataclass(frozen=True, slots=True)
class DirectoryHead:
    """Текущая ревизия справочника. changed_at = None — справочник не меняли после установки."""

    name: DirectoryName
    revision: int
    changed_at: datetime | None


@dataclass(frozen=True, slots=True)
class DirectoryContent:
    """Справочник с записями."""

    head: DirectoryHead
    items: Sequence[DirectoryItem]


@dataclass(frozen=True, slots=True)
class DirectoryChange:
    """Запрос замены: ожидаемая ревизия из If-Match, причина и новые записи."""

    name: DirectoryName
    expected_revision: int
    reason: str
    items: Sequence[DirectoryItem]


@dataclass(frozen=True, slots=True)
class DirectoryRevisionRecord:
    """Строка DirectoryRevision: кто, когда и почему поменял справочник, и записи до и после."""

    name: DirectoryName
    revision: int
    actor: Actor
    reason: str
    before: Sequence[DirectoryItem]
    after: Sequence[DirectoryItem]


class DirectoryStore(Protocol):
    """Справочники в PostgreSQL."""

    async def heads(self) -> Sequence[DirectoryHead]:
        """Ревизии всех справочников."""
        ...

    async def head(self, name: DirectoryName, lock: bool = False) -> DirectoryHead:
        """Ревизия справочника; lock — под блокировкой строки до конца транзакции."""
        ...

    async def items(self, name: DirectoryName) -> Sequence[DirectoryItem]:
        """Записи справочника в устойчивом порядке."""
        ...

    async def replace(self, name: DirectoryName, items: Sequence[DirectoryItem]) -> None:
        """Заменяет записи. InvalidDirectoryError — нарушено ограничение БД; DirectoryInUseError — удаляемая
        запись нужна алертам или другому справочнику."""
        ...

    async def record_revision(self, record: DirectoryRevisionRecord) -> DirectoryHead:
        """Пишет DirectoryRevision и поднимает ревизию справочника до record.revision."""
        ...


class DirectorySchemas(Protocol):
    """JSON Schema справочников (contracts/directories.schema.json)."""

    def normalize(self, name: DirectoryName, items: Sequence[DirectoryItem]) -> list[dict[str, Any]]:
        """Проверяет записи и дополняет пропущенные поля значениями по умолчанию.

        Не прошли проверку — InvalidDirectoryError со списком проблем.
        """
        ...


class InvalidDirectoryError(Exception):
    """Записи не прошли проверку: 422 invalid_directory, проблемы — в problems."""

    def __init__(self, message: str, problems: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.problems = list(problems)


class DirectoryInUseError(Exception):
    """Удаляемая запись нужна алертам или другому справочнику: 409 directory_in_use."""


class DirectoryRevisionConflictError(Exception):
    """If-Match не совпал с текущей ревизией: 409 revision_conflict."""


class UnknownDirectoryError(Exception):
    """Справочника с таким именем нет: 404."""
