"""Фабрики колонок для миграций: UUID-ключи, время в UTC, проверка допустимых значений (NFR-6)."""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


def uuid_pk(name: str = "id") -> sa.Column[Any]:
    """Первичный ключ UUID, генерируется в БД."""
    return sa.Column(name, postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def uuid_column(name: str, nullable: bool = False) -> sa.Column[Any]:
    """Колонка UUID без ключа (для составных ключей партиционированных таблиц)."""
    return sa.Column(
        name, postgresql.UUID(as_uuid=True), nullable=nullable, server_default=sa.text("gen_random_uuid()")
    )


def utc_time(name: str, nullable: bool = False) -> sa.Column[Any]:
    """Время с часовым поясом. Приложение пишет только UTC (NFR-6)."""
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def created_at(name: str = "created_at") -> sa.Column[Any]:
    """Момент создания строки по часам БД."""
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"))


def foreign_uuid(name: str, target: str, nullable: bool = False, ondelete: str = "RESTRICT") -> sa.Column[Any]:
    """Ссылка на UUID другой таблицы."""
    return sa.Column(name, postgresql.UUID(as_uuid=True), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def one_of(column: str, values: Sequence[str], name: str) -> sa.CheckConstraint:
    """Проверка, что текстовая колонка принимает только перечисленные значения.

    Вместо типа ENUM в PostgreSQL: новое значение добавляется простой заменой CHECK, без блокирующего ALTER TYPE.
    """
    quoted = ", ".join(f"'{value}'" for value in values)
    return sa.CheckConstraint(f"{column} IN ({quoted})", name=name)


def text_array(name: str) -> sa.Column[Any]:
    """Массив строк (scopes, channels, events)."""
    return sa.Column(name, postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'"))


def json_object(name: str, nullable: bool = False) -> sa.Column[Any]:
    """JSONB-объект, по умолчанию пустой."""
    return sa.Column(name, postgresql.JSONB(), nullable=nullable, server_default=None if nullable else sa.text("'{}'"))
