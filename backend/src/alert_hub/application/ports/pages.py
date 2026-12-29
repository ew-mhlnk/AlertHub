"""Постраничное чтение списков курсором (ТЗ 7.2: «пагинация списков курсором»).

Курсор — позиция последней отданной строки (время и id), а не номер страницы: новые строки, пришедшие между
запросами, не сдвигают страницы и не дают дублей или пропусков.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SortOrder:
    """Порядок списка: по какому полю и в какую сторону. Пустые значения всегда в конце."""

    field: str
    descending: bool


@dataclass(frozen=True, slots=True)
class PageCursor:
    """Последняя строка предыдущей страницы: значение сортировки (без order — время) и id."""

    position: datetime | str
    row_id: UUID
    order: SortOrder | None = None


@dataclass(frozen=True, slots=True)
class PageRequest:
    """Откуда (None — с начала), сколько строк и в каком порядке (None — обычный порядок списка, по времени)."""

    after: PageCursor | None
    limit: int
    order: SortOrder | None = None


@dataclass(frozen=True, slots=True)
class Page[Item]:
    """Строки страницы и курсор следующей (None — страница последняя)."""

    items: Sequence[Item]
    next_cursor: PageCursor | None
