"""SequenceTracker: проверка сквозного seq трекера — пропуск, опоздание, сброс (ТЗ 5.3; AGENTS 4, пп. 3, 19)."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from alert_hub.domain.models.telemetry import SeqRange, TelemetryMessage
from alert_hub.domain.models.unit import UnitSequence


class SequenceVerdict(StrEnum):
    """Что значит seq пришедшего сообщения."""

    FIRST_CONTACT = "first_contact"
    NEXT = "next"
    GAP = "gap"
    OLD = "old"
    RESET = "reset"


@dataclass(frozen=True, slots=True)
class SequenceDecision:
    """Итог проверки: новое состояние счётчика и, если есть, пропуск для дозапроса."""

    verdict: SequenceVerdict
    sequence: UnitSequence
    gap: SeqRange | None = None


class SequenceTracker:
    """Сравнивает seq сообщения с последним известным seq трекера. Чистая логика, без БД.

    Дедупликация — не здесь, а по message_id (NFR-2): сюда попадают только новые сообщения.
    """

    def __init__(self, reset_tolerance: timedelta) -> None:
        self._reset_tolerance = reset_tolerance

    def execute(self, current: UnitSequence | None, message: TelemetryMessage) -> SequenceDecision:
        """Возвращает решение по сообщению.

        Принимает текущий счётчик (None — трекер пишет впервые) и сообщение. Первое сообщение трекера
        задаёт точку отсчёта: историю до первого контакта не дозапрашиваем, иначе при запуске Alert Hub
        пришлось бы тянуть из PFT по 7 дней на каждый трекер.
        """
        if current is None:
            first = UnitSequence(message.unit_id, epoch=0, last_seq=message.seq, last_recorded_at=message.recorded_at)
            return SequenceDecision(SequenceVerdict.FIRST_CONTACT, first)
        if message.seq > current.last_seq:
            return _forward(current, message)
        return self._backward(current, message)

    def _backward(self, current: UnitSequence, message: TelemetryMessage) -> SequenceDecision:
        if self._is_reset(current, message):
            restarted = UnitSequence(
                message.unit_id, epoch=current.epoch + 1, last_seq=message.seq, last_recorded_at=message.recorded_at
            )
            return SequenceDecision(SequenceVerdict.RESET, restarted)
        # Опоздавшее сообщение (например, дозапрошенное через REST): счётчик не двигаем.
        return SequenceDecision(SequenceVerdict.OLD, current)

    def _is_reset(self, current: UnitSequence, message: TelemetryMessage) -> bool:
        # Меньший seq с заметно более новым временем — это не опоздание, а новый счётчик (п. 19).
        if message.seq >= current.last_seq or current.last_recorded_at is None:
            return False
        return message.recorded_at - current.last_recorded_at > self._reset_tolerance


def _forward(current: UnitSequence, message: TelemetryMessage) -> SequenceDecision:
    if message.seq == current.last_seq + 1:
        return SequenceDecision(SequenceVerdict.NEXT, _advance(current, message))
    gap = SeqRange(first_seq=current.last_seq + 1, last_seq=message.seq - 1)
    return SequenceDecision(SequenceVerdict.GAP, _advance(current, message), gap)


def _advance(current: UnitSequence, message: TelemetryMessage) -> UnitSequence:
    return replace(
        current, last_seq=message.seq, last_recorded_at=_latest(current.last_recorded_at, message.recorded_at)
    )


def _latest(known: datetime | None, candidate: datetime) -> datetime:
    if known is None or candidate > known:
        return candidate
    return known
