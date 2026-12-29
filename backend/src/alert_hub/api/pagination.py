"""Курсор страницы в HTTP: непрозрачная строка base64url с местом последней строки в списке (ТЗ 7.2).

Клиент не должен разбирать курсор — только передавать next_cursor обратно. Битый курсор — 400.
"""

import base64
import binascii
import json
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Query

from alert_hub.application.ports.pages import PageCursor, PageRequest, SortOrder

DEFAULT_LIMIT, MAX_LIMIT = 50, 200
_BROKEN = "Курсор повреждён или выдан для другой сортировки: передайте next_cursor из предыдущего ответа"

CursorQuery = Annotated[str | None, Query(max_length=512)]
LimitQuery = Annotated[int, Query(ge=1, le=MAX_LIMIT)]


class InvalidCursorError(Exception):
    """Курсор не выдан этим API или повреждён: ответ 400."""


def encode_cursor(cursor: PageCursor | None) -> str | None:
    """next_cursor для ответа; None — страница последняя."""
    if cursor is None:
        return None
    position = cursor.position
    place = {"at": position.isoformat()} if isinstance(position, datetime) else {"value": position}
    raw = json.dumps({**place, "id": str(cursor.row_id), **_order_key(cursor.order)}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def page_request(cursor: str | None, limit: int, order: SortOrder | None = None) -> PageRequest:
    """Запрос страницы из параметров cursor, limit и сортировки."""
    return PageRequest(after=None if cursor is None else _decode(cursor, order), limit=limit, order=order)


def _order_key(order: SortOrder | None) -> dict[str, str]:
    return {} if order is None else {"order": f"{order.field}.{'desc' if order.descending else 'asc'}"}


def _decode(cursor: str, order: SortOrder | None) -> PageCursor:
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode()))
        # Курсор одной сортировки в другой указывал бы на случайное место списка.
        if decoded.get("order") != _order_key(order).get("order"):
            raise ValueError("другая сортировка")
        return PageCursor(_position(decoded, order), UUID(decoded["id"]), order)
    except (binascii.Error, ValueError, KeyError, TypeError, AttributeError) as error:
        raise InvalidCursorError(_BROKEN) from error


def _position(decoded: dict[str, str], order: SortOrder | None) -> datetime | str:
    if order is not None:
        value = decoded["value"]
        if not isinstance(value, str) or "\x00" in value:
            raise ValueError("значение сортировки — строка")
        return value
    sort_at = datetime.fromisoformat(decoded["at"])
    if sort_at.utcoffset() is None:
        raise ValueError("время без часового пояса")
    return sort_at
