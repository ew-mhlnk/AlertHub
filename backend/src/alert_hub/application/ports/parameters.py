"""Порт параметров приёма данных из справочника parameters (FR-11: пороги не хардкодим)."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol


class MissingParameterError(Exception):
    """В справочнике parameters нет обязательного ключа или значение не того типа."""


@dataclass(frozen=True, slots=True)
class IngestionParameters:
    """Пороги этапа 1. Значения по умолчанию заводит миграция 0008, правятся через справочник.

    clock_future_tolerance — п. 18: насколько recorded_at может опережать received_at.
    pft_history_limit — п. 18 и 5.1 п. 7: сколько PFT хранит телеметрию.
    seq_reset_tolerance — п. 19: насколько новее должно быть показание с меньшим seq, чтобы считать это сбросом.
    units_state_interval, units_registry_interval — периодичность сверки 5.4 (5 минут и час).
    """

    clock_future_tolerance: timedelta
    pft_history_limit: timedelta
    seq_reset_tolerance: timedelta
    units_state_interval: timedelta
    units_registry_interval: timedelta


class IngestionParametersSource(Protocol):
    """Чтение параметров приёма данных."""

    async def load(self) -> IngestionParameters:
        """Возвращает текущие параметры. Нет ключа — MissingParameterError."""
        ...
