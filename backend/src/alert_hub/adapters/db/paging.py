"""Постраничное чтение по ключу (время, id) для списков API (application/ports/pages.py).

Запрос берёт limit + 1 строку: лишняя говорит, что есть следующая страница.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from alert_hub.application.ports.pages import Page, PageCursor, PageRequest


def cursor_values(page: PageRequest) -> dict[str, Any]:
    """Параметры :after_at, :after_id и :limit для запроса страницы."""
    after = page.after
    return {
        "after_at": None if after is None else after.position,
        "after_id": None if after is None else after.row_id,
        "limit": page.limit + 1,
    }


def page_of[Item](items: Sequence[Item], page: PageRequest, key: Callable[[Item], tuple[datetime, UUID]]) -> Page[Item]:
    """Страница из limit + 1 прочитанных строк; key — (время, id) строки для курсора."""
    shown = list(items[: page.limit])
    if len(items) <= page.limit:
        return Page(shown, None)
    sort_at, row_id = key(shown[-1])
    return Page(shown, PageCursor(sort_at, row_id))
