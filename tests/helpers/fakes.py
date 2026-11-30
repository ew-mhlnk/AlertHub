"""Подделки портов для модульных тестов."""

import asyncio


class FakeProbe:
    """Зависимость для /health/ready, которая отвечает (ok), падает (fail) или зависает (hang)."""

    def __init__(self, name: str, behaviour: str = "ok") -> None:
        self.name = name
        self._behaviour = behaviour

    async def check(self) -> None:
        """Ведёт себя по заданному сценарию."""
        if self._behaviour == "fail":
            raise ConnectionError("host db.internal:5432 refused")
        if self._behaviour == "hang":
            await asyncio.sleep(10)
