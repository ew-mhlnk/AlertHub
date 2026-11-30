"""Ящики заглушки каналов и управляемые сбои: тесты проверяют доставку, повторы и резервный канал (NFR-11)."""

from dataclasses import dataclass, field

CHANNELS = ("mail", "telegram", "viber", "truckoffice", "webhook")


@dataclass
class Failure:
    """Следующие times запросов канала получат status_code (500 — временный сбой, 400 — постоянный)."""

    status_code: int
    times: int


@dataclass
class Inbox:
    """Принятые сообщения по каналам и запланированные сбои."""

    messages: dict[str, list[dict[str, object]]] = field(default_factory=dict)
    failures: dict[str, Failure] = field(default_factory=dict)

    def accept(self, channel: str, message: dict[str, object]) -> int:
        """Сохраняет сообщение и возвращает его номер в ящике."""
        self.messages.setdefault(channel, []).append(message)
        return len(self.messages[channel])

    def planned_failure(self, channel: str) -> int | None:
        """Код ошибки, если для канала запланирован сбой (и уменьшает счётчик)."""
        failure = self.failures.get(channel)
        if failure is None or failure.times <= 0:
            return None
        failure.times -= 1
        return failure.status_code

    def clear(self, channel: str) -> None:
        """Очищает ящик и сбои канала."""
        self.messages.pop(channel, None)
        self.failures.pop(channel, None)


INBOX = Inbox()
