"""Системные часы в UTC — реализация порта Clock (NFR-6)."""

from datetime import UTC, datetime


class SystemClock:
    """Текущее время сервера в UTC. Синхронизация часов — NTP на серверах (AGENTS 1)."""

    def now(self) -> datetime:
        """Текущий момент, tz-aware UTC."""
        return datetime.now(UTC)
