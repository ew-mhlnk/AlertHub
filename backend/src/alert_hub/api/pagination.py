"""Курсор страницы в HTTP: непрозрачная строка base64url с временем и id последней строки (ТЗ 7.2).

Клиент не должен разбирать курсор — только передавать next_cursor обратно. Битый курсор — 400.
"""

import base64
import binascii
import json
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Query

from alert_hub.application.ports.pages import PageCursor, PageRequest

DEFAULT_LIMIT, MAX_LIMIT = 50, 200

CursorQuery = Annotated[str | None, Query(max_length=512)]
LimitQuery = Annotated[int, Query(ge=1, le=MAX_LIMIT)]


class InvalidCursorError(Exception):
    """Курсор не выдан этим API или повреждён: ответ 400."""


def encode_cursor(cursor: PageCursor | None) -> str | None:
    """next_cursor для ответа; None — страница последняя."""
    if cursor is None:
        return None
    raw = json.dumps({"at": cursor.sort_at.isoformat(), "id": str(cursor.row_id)}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def page_request(cursor: str | None, limit: int) -> PageRequest:
    """Запрос страницы из параметров cursor и limit."""
    return PageRequest(after=None if cursor is None else _decode(cursor), limit=limit)


def _decode(cursor: str) -> PageCursor:
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode()))
        sort_at = datetime.fromisoformat(decoded["at"])
        row_id = UUID(decoded["id"])
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise InvalidCursorError("Курсор повреждён: передайте next_cursor из предыдущего ответа") from error
    if sort_at.utcoffset() is None:
        raise InvalidCursorError("Курсор повреждён: передайте next_cursor из предыдущего ответа")
    return PageCursor(sort_at, row_id)
