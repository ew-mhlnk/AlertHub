"""Постраничное чтение списков курсором (ТЗ 7.2: «пагинация списков курсором»).

Курсор — позиция последней отданной строки (время и id), а не номер страницы: новые строки, пришедшие между
запросами, не сдвигают страницы и не дают дублей или пропусков.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PageCursor:
    """Позиция в списке: время сортировки и id последней строки предыдущей страницы."""

    sort_at: datetime
    row_id: UUID


@dataclass(frozen=True, slots=True)
class PageRequest:
    """Откуда (None — с начала) и сколько строк."""

    after: PageCursor | None
    limit: int


@dataclass(frozen=True, slots=True)
class Page[Item]:
    """Строки страницы и курсор следующей (None — страница последняя)."""

    items: Sequence[Item]
    next_cursor: PageCursor | None
