"""Списки API с сортировкой по любому столбцу: по времени (обычный порядок) или по выбранному полю.

Все варианты запроса собираются один раз при загрузке модуля из выражений этого пакета; из запроса клиента в SQL
попадают только параметры. Любое поле сортируется как текст: так место в списке целиком лежит в курсоре.
Пустые значения в конце при любом направлении. Без сортировки запрос прежний и идёт по индексу времени.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import Row, TextClause, text
from sqlalchemy.ext.asyncio import AsyncConnection

from alert_hub.adapters.db.paging import cursor_values
from alert_hub.application.ports.pages import PageCursor, PageRequest, SortOrder

type ListQueries = Mapping[SortOrder | None, TextClause]


@dataclass(frozen=True, slots=True)
class ListSpec:
    """Из чего собрать запросы списка. source — «FROM … WHERE …», к нему добавляется условие страницы."""

    columns: str
    source: str
    time: str
    sorts: Mapping[StrEnum, str]
    row_id: str = "id"
    group_by: str = ""


def list_queries(spec: ListSpec) -> ListQueries:
    """Запрос на каждое поле и направление; None — от новых к старым."""
    after = (
        f"(CAST(:after_at AS timestamptz) IS NULL OR ({spec.time}, {spec.row_id}) < "
        "(CAST(:after_at AS timestamptz), :after_id))"
    )
    queries: dict[SortOrder | None, TextClause] = {
        None: _query(spec, spec.time, after, f"{spec.time} DESC, {spec.row_id} DESC")
    }
    for field, expression in spec.sorts.items():
        for descending in (False, True):
            queries[SortOrder(field.value, descending)] = _sorted_query(spec, expression, descending)
    return queries


async def read_page(
    connection: AsyncConnection, queries: ListQueries, values: Mapping[str, Any], page: PageRequest
) -> tuple[Sequence[Row[Any]], PageCursor | None]:
    """Строки страницы и курсор следующей."""
    rows = (await connection.execute(queries[page.order], {**values, **cursor_values(page)})).all()
    shown = rows[: page.limit]
    if len(rows) <= page.limit:
        return shown, None
    return shown, PageCursor(shown[-1].sort_value, shown[-1].id, page.order)


def by_text(column: str) -> str:
    """Текст без учёта регистра; NULL — пустое значение."""
    return f"lower(COALESCE({column}, ''))"


def by_time(column: str) -> str:
    """Время с точностью до микросекунд."""
    return f"to_char({column} AT TIME ZONE 'UTC', 'YYYYMMDDHH24MISSUS')"


def by_number(expression: str) -> str:
    """Неотрицательное целое."""
    return f"lpad(CAST({expression} AS text), 10, '0')"


def by_rank(column: str, ranked: Sequence[StrEnum]) -> str:
    """Место значения в перечне (до девяти значений)."""
    known = ", ".join(f"'{item.value}'" for item in ranked)
    return f"COALESCE(CAST(array_position(ARRAY[{known}], CAST({column} AS text)) AS text), '')"


def _sorted_query(spec: ListSpec, expression: str, descending: bool) -> TextClause:
    value = "CAST(:after_at AS text)"
    # Первый признак держит пустые значения в конце: при убывании он обратный.
    empty, compare, direction = ("<> ''", "<", "DESC") if descending else ("= ''", ">", "ASC")
    after = (
        f"({value} IS NULL OR ({expression} {empty}, {expression}, {spec.row_id}) {compare} "
        f"({value} {empty}, {value}, :after_id))"
    )
    order = f"{expression} {empty} {direction}, {expression} {direction}, {spec.row_id} {direction}"
    return _query(spec, expression, after, order)


def _query(spec: ListSpec, sort_value: str, after: str, order: str) -> TextClause:
    return text(
        f"SELECT {spec.columns}, {sort_value} AS sort_value {spec.source} AND {after} {spec.group_by} "
        f"ORDER BY {order} LIMIT :limit"
    )
