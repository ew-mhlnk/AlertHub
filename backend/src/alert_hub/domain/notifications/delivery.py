"""Итог попытки отправки и что делать дальше: повтор с паузой, резервный канал или сдаться (FR-51, FR-52).

Повторы — новые задачи scheduled_jobs с run_at по графику пауз, а не ожидание в памяти (AGENTS 3, пп. 5, 10).
"""

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from alert_hub.domain.models.enums import Channel


class DeliveryStatus(StrEnum):
    """Строка журнала доставки Delivery.status (FR-52).

    digested — уведомление не отправлено отдельно, а попадёт в сводку (AGENTS 4, п. 26).
    """

    DELIVERED = "delivered"
    TEMPORARY_FAILURE = "temporary_failure"
    PERMANENT_FAILURE = "permanent_failure"
    DIGESTED = "digested"


class NextStep(StrEnum):
    """Что делать после попытки.

    give_up — эта цепочка закончилась, но сотрудник уже получил уведомление другим каналом.
    exhausted — ни основной, ни резервный канал не сработали: нужен TECH-DELIVERY (AGENTS 4, п. 26).
    """

    DONE = "done"
    RETRY = "retry"
    FALLBACK = "fallback"
    GIVE_UP = "give_up"
    EXHAUSTED = "exhausted"


@dataclass(frozen=True, slots=True)
class RetrySchedule:
    """Паузы между попытками одного канала (FR-51: например 10 с, 1 мин, 5 мин). Попыток — пауз + 1."""

    delays: tuple[timedelta, ...]

    @property
    def max_attempts(self) -> int:
        """Сколько всего попыток по одному каналу."""
        return len(self.delays) + 1


@dataclass(frozen=True, slots=True)
class DeliveryAttempt:
    """Какая попытка сейчас: канал, номер (с 1), резервная ли и какой резервный канал у назначения."""

    channel: Channel
    attempt: int
    is_fallback: bool
    fallback_channel: Channel | None


@dataclass(frozen=True, slots=True)
class DeliveryDecision:
    """Следующий шаг. delay — пауза до повтора; channel — канал следующей попытки."""

    step: NextStep
    delay: timedelta | None = None
    channel: Channel | None = None


def decide_next_step(
    attempt: DeliveryAttempt, status: DeliveryStatus, schedule: RetrySchedule, delivered_elsewhere: bool
) -> DeliveryDecision:
    """Решение по итогу попытки (FR-51).

    Временная ошибка повторяется, пока не исчерпан график; постоянная (неверный адрес, 4xx) не повторяется.
    После неудачи основного канала — резервный, если он есть и сотрудник ещё ничего не получил.
    """
    if status in (DeliveryStatus.DELIVERED, DeliveryStatus.DIGESTED):
        return DeliveryDecision(NextStep.DONE)
    if status is DeliveryStatus.TEMPORARY_FAILURE and attempt.attempt < schedule.max_attempts:
        return DeliveryDecision(NextStep.RETRY, delay=schedule.delays[attempt.attempt - 1], channel=attempt.channel)
    return _after_channel_chain(attempt, delivered_elsewhere)


def _after_channel_chain(attempt: DeliveryAttempt, delivered_elsewhere: bool) -> DeliveryDecision:
    # Цепочка попыток канала кончилась: дошло другим каналом — хватит; иначе резервный канал или TECH-DELIVERY.
    if delivered_elsewhere:
        return DeliveryDecision(NextStep.GIVE_UP)
    fallback = attempt.fallback_channel
    if not attempt.is_fallback and fallback is not None and fallback is not attempt.channel:
        return DeliveryDecision(NextStep.FALLBACK, channel=fallback)
    return DeliveryDecision(NextStep.EXHAUSTED)
