"""Порты модулей Rules и Alerts: показания, доказательства, параметры правил (ТЗ 6.1; AGENTS 4, пп. 16, 22)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from alert_hub.application.ports.alerts import AlertsStore
from alert_hub.application.ports.trips import TripRepository
from alert_hub.domain.models.enums import ReeferMode
from alert_hub.domain.models.reading import Reading, Signal


@dataclass(frozen=True, slots=True)
class ReadingWindow:
    """Какие показания нужны правилу: трекер, сигналы и интервал recorded_at [since, until)."""

    unit_id: str
    signals: frozenset[Signal]
    since: datetime
    until: datetime | None = None


class ReadingRepository(Protocol):
    """Показания трекеров с верным временем устройства: по ним правила считают окна (FR-12; AGENTS 4, п. 6)."""

    async def add_all(self, readings: Sequence[Reading]) -> None:
        """Сохраняет показания одного сообщения."""
        ...

    async def window(self, query: ReadingWindow) -> Sequence[Reading]:
        """Показания по возрастанию recorded_at."""
        ...

    async def latest_recorded_at(self, unit_id: str, since: datetime, until: datetime | None) -> datetime | None:
        """Время последнего показания трекера в интервале (для повторного прогона правил, AGENTS 4, п. 20)."""
        ...


class EvidenceWriter(Protocol):
    """Доказательства нарушения: только добавление (AGENTS 4, п. 16; 9.4)."""

    async def append(self, alert_id: UUID, readings: Sequence[Reading]) -> None:
        """Добавляет показания к доказательствам алерта."""
        ...


@dataclass(frozen=True, slots=True)
class RulesParameters:
    """Параметры правил из справочника parameters (FR-11).

    lookback — насколько назад от показания смотреть окно: должен быть больше самой длинной задержки N
    и окна авто-закрытия M. reefer_mode_codes — перевод TIREIS.REGIMHOU в режим (4.1.1, не подтверждён).
    rerun_lookback — окно повторного прогона рейса (AGENTS 4, п. 20): длиннее lookback, чтобы проверялось
    и начало долгого рейса, но ограничено, чтобы многодневный рейс не давал огромную выборку.
    """

    lookback: timedelta
    reefer_mode_codes: Mapping[int, ReeferMode]
    rerun_lookback: timedelta
    order_hygiene_from: Mapping[str, datetime] = field(default_factory=dict)
    """Проверка заказа → с какой даты создания заказа она действует. Нет ключа — проверяются все заказы (D-14)."""

    def window_for(self, rerun: bool) -> timedelta:
        """Окно назад от показания: для повторного прогона — не меньше обычного."""
        return max(self.lookback, self.rerun_lookback) if rerun else self.lookback


class RulesParametersSource(Protocol):
    """Чтение параметров правил."""

    async def load(self) -> RulesParameters:
        """Текущие параметры. Нет ключа — MissingParameterError."""
        ...


class RulesStore(AlertsStore, Protocol):
    """Репозитории правил и алертов внутри текущей транзакции.

    Алерт, назначения получателей и задачи отправки пишутся в одной транзакции (AGENTS 3, п. 10).
    """

    @property
    def readings(self) -> ReadingRepository:
        """Показания."""
        ...

    @property
    def trips(self) -> TripRepository:
        """Рейсы."""
        ...

    @property
    def evidence(self) -> EvidenceWriter:
        """Доказательства."""
        ...


class TechnicalAlertStore(AlertsStore, Protocol):
    """Хранилище для технических алертов: алерты, журнал, получатели и справочник типов (AGENTS 4, п. 14)."""
