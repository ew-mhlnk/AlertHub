"""Порт сроков хранения: месячные партиции журналов и устаревшие строки (AGENTS 4, п. 23; D-5).

Сроки задаёт справочник retention_policies. Журналы «только добавление» не чистятся построчно: целиком
устаревшая месячная партиция удаляется, поэтому журнал остаётся неизменяемым, а удаление дешёвое.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    """Строка retention_policies: вид данных и сколько их хранить."""

    data_kind: str
    retention: timedelta


class RetentionStore(Protocol):
    """Хранилище, которое умеет готовить и удалять партиции. Каждый вызов — своя транзакция."""

    async def policies(self) -> Sequence[RetentionPolicy]:
        """Сроки из справочника."""
        ...

    async def prepare_partitions(self, now: datetime, months_ahead: int) -> None:
        """Создаёт партиции журналов с текущего месяца на months_ahead вперёд (если их ещё нет)."""
        ...

    async def purge(self, policy: RetentionPolicy, cutoff: datetime) -> int | None:
        """Удаляет данные вида policy.data_kind старше cutoff: сколько партиций или строк удалено.

        None — для этого вида данных удаление не поддерживается (справочник назвал неизвестный вид).
        """
        ...
