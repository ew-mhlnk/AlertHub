"""Debouncer: ждёт тишины по рейсу, потому что одно сохранение в FoxPro — это несколько записей (ТЗ 5.10)."""

from dataclasses import dataclass


@dataclass(slots=True)
class _Waiting:
    first_change: float
    last_change: float


class Debouncer:
    """Копит изменённые рейсы и отдаёт те, что не менялись quiet_sec, но не держит дольше max_wait_sec."""

    def __init__(self, quiet_sec: float, max_wait_sec: float) -> None:
        self._quiet_sec = quiet_sec
        self._max_wait_sec = max_wait_sec
        self._waiting: dict[str, _Waiting] = {}

    def touch(self, trip_id: str, now: float) -> None:
        """Рейс изменился: отсчёт тишины начинается заново."""
        waiting = self._waiting.setdefault(trip_id, _Waiting(now, now))
        waiting.last_change = now

    def take_due(self, now: float) -> set[str]:
        """Рейсы, которые пора прочитать. Из ожидания они убираются."""
        due = {trip_id for trip_id, waiting in self._waiting.items() if self._is_due(waiting, now)}
        for trip_id in due:
            del self._waiting[trip_id]
        return due

    def waiting(self) -> frozenset[str]:
        """Рейсы, которые ещё правят: полная сверка их пропускает, чтобы не отправить половину правки."""
        return frozenset(self._waiting)

    def _is_due(self, waiting: _Waiting, now: float) -> bool:
        return now - waiting.last_change >= self._quiet_sec or now - waiting.first_change >= self._max_wait_sec
