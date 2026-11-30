"""Сводки при шторме алертов: много уведомлений одному получателю склеиваются в одно (AGENTS 4, п. 26)."""

from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True, slots=True)
class DigestPolicy:
    """Если за window получатель уже получил threshold уведомлений, следующие уходят одной сводкой.

    threshold = 0 выключает сводки. Типы с AlertType.digest_allowed = false (FR-3, FR-4) не склеиваются никогда.
    """

    window: timedelta
    threshold: int


def should_digest(policy: DigestPolicy, digest_allowed: bool, delivered_in_window: int) -> bool:
    """True — уведомление не отправлять отдельно, а отложить в сводку."""
    if not digest_allowed or policy.threshold <= 0:
        return False
    return delivered_in_window >= policy.threshold
