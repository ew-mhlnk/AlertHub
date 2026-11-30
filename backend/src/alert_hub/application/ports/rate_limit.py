"""Порт счётчика запросов клиента для лимита частоты (ТЗ 7.2; AGENTS 4, п. 25)."""

from dataclasses import dataclass
from typing import Protocol


class CounterUnavailableError(Exception):
    """Хранилище счётчиков (Redis) недоступно."""


@dataclass(frozen=True, slots=True)
class WindowCount:
    """Сколько запросов автор сделал в текущем окне и через сколько секунд окно сменится."""

    count: int
    resets_in_sec: int


class RequestCounter(Protocol):
    """Счётчик запросов в окне фиксированной длины."""

    async def increment(self, caller_key: str, window_sec: int) -> WindowCount:
        """Учитывает запрос и возвращает счёт окна. Ошибка хранилища — CounterUnavailableError."""
        ...


@dataclass(frozen=True, slots=True)
class ApiParameters:
    """Параметры API из справочника parameters (FR-11)."""

    rate_limit_per_minute: int


class ApiParametersSource(Protocol):
    """Чтение параметров API с коротким кэшем."""

    async def load(self) -> ApiParameters:
        """Текущие параметры; нет ключа — MissingParameterError."""
        ...
