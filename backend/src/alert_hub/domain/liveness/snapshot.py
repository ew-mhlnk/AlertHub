"""Снимок для проверки молчания и итоговый план действий (FR-8, FR-9, FR-10, FR-16).

Снимок собирается одним чтением на все трекеры, а решения принимаются в памяти: так проверка 5 000 трекеров
раз в минуту — это несколько запросов, а не тысячи (NFR-3; AGENTS 4, п. 32).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from alert_hub.domain.alerts.statuses import CLOSED_ALERT_STATUSES
from alert_hub.domain.liveness.thresholds import SilenceLadder, SilenceSubject, SilenceThreshold, TripContext
from alert_hub.domain.models.alert import Alert

FR_7 = "FR-7"
FR_8 = "FR-8"
FR_9 = "FR-9"
FR_10 = "FR-10"
LIVENESS_TYPE_CODES: tuple[str, ...] = (FR_8, FR_9, FR_10)
"""Типы алертов по отдельному трекеру, которые ведёт проверка молчания."""

AlertKey = tuple[str, str, str]
"""(type_code, unit_id, sensor или пустая строка): один открытый алерт на ключ, как dedup_key (AGENTS 4, п. 1)."""


def alert_key(type_code: str, unit_id: str, sensor: str | None = None) -> AlertKey:
    """Ключ алерта молчания по трекеру (и датчику для FR-9)."""
    return (type_code, unit_id, sensor or "")


def is_open(alert: Alert | None) -> bool:
    """True — алерт есть и ещё не закрыт."""
    return alert is not None and alert.status not in CLOSED_ALERT_STATUSES


def silent_since(seen_at: datetime | None, monitoring_since: datetime) -> datetime:
    """С какого момента считать молчание: последние данные, но не раньше начала контроля.

    Трекер, который ни разу не присылал данные, молчит с момента появления в реестре (ТЗ 9, этап 5), а трекер
    после обслуживания — с момента выхода из него: дни ремонта не превращаются в мгновенный алерт.
    """
    if seen_at is None or seen_at < monitoring_since:
        return monitoring_since
    return seen_at


@dataclass(frozen=True, slots=True)
class UnitWatch:
    """Трекер под контролем.

    monitoring_since — с какого момента он контролируется: добавлен в реестр или вышел из обслуживания.
    in_maintenance — режим обслуживания включён и не истёк (FR-16). trip_id / tms_trip_id — рейс, на котором
    трекер стоит сейчас; нет рейса — контекст «вне рейса» и длинные пороги (ТЗ 10.1).
    """

    unit_id: str
    monitoring_since: datetime
    in_maintenance: bool = False
    trip_id: UUID | None = None
    tms_trip_id: str | None = None

    @property
    def context(self) -> TripContext:
        """Контекст для выбора порогов."""
        return TripContext.OFF_TRIP if self.trip_id is None else TripContext.IN_TRIP


@dataclass(frozen=True, slots=True)
class SilenceSnapshot:
    """Всё, что нужно для решения.

    seen — время приёма последнего показания с верным временем устройства (LastSeen.last_received_at) по трекеру
    и датчику. latest — последний алерт (открытый или закрытый) на каждый ключ. opening_allowed — FR-15 и пауза.
    """

    now: datetime
    units: tuple[UnitWatch, ...]
    seen: Mapping[str, Mapping[str, datetime]]
    latest: Mapping[AlertKey, Alert]
    ladder: SilenceLadder
    opening_allowed: bool


@dataclass(frozen=True, slots=True)
class SilenceOpening:
    """Открыть алерт молчания. silent_since — с какого момента нет данных (для журнала)."""

    subject: SilenceSubject
    unit: UnitWatch
    threshold: SilenceThreshold
    silent_since: datetime
    sensor: str | None = None


@dataclass(frozen=True, slots=True)
class SilenceResolution:
    """Закрыть алерт: data_received — данные появились; maintenance — трекер на обслуживании (FR-16)."""

    alert: Alert
    reason: str


@dataclass(frozen=True, slots=True)
class SilenceLevelUp:
    """Молчание дошло до ступени threshold (уровень выше 0): подключить её роль, если ещё не подключена."""

    alert: Alert
    unit: UnitWatch
    threshold: SilenceThreshold


@dataclass(slots=True)
class SilencePlan:
    """Что сделать по итогам проверки. Каждое действие выполняется своей транзакцией."""

    openings: list[SilenceOpening] = field(default_factory=list)
    resolutions: list[SilenceResolution] = field(default_factory=list)
    level_ups: list[SilenceLevelUp] = field(default_factory=list)
