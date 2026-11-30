"""Связь с PFT по heartbeat и пауза контроля молчания (FR-7, FR-15; ТЗ 5.1, п. 5; AGENTS 4, п. 25)."""

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, slots=True)
class PftLinkState:
    """Что известно о связи с PFT.

    last_heartbeat_at — время отправки самого свежего heartbeat (по часам PFT, не позже момента приёма).
    watch_started_at — когда воркер начал слушать heartbeat (последний старт любой реплики).
    silence_grace_until — до какого момента FR-8 и FR-9 не создаются: после восстановления связи и после
    старта воркера, пока LastSeen не догнал реальность (AGENTS 4, п. 25).
    """

    last_heartbeat_at: datetime | None
    watch_started_at: datetime
    silence_grace_until: datetime | None = None


def is_link_lost(state: PftLinkState, now: datetime, timeout: timedelta) -> bool:
    """True — heartbeat не приходил дольше timeout (FR-7, по умолчанию 2 минуты).

    Отсчёт идёт и от старта наблюдения: после собственного простоя Alert Hub не объявляет «нет связи»
    по устаревшему времени, пока не прошёл полный timeout с момента, как он снова слушает heartbeat.
    """
    reference = state.watch_started_at
    if state.last_heartbeat_at is not None and state.last_heartbeat_at > reference:
        reference = state.last_heartbeat_at
    return now - reference > timeout


def is_fresh_heartbeat(sent_at: datetime, now: datetime, timeout: timedelta) -> bool:
    """True — heartbeat свежий и подтверждает, что связь есть сейчас.

    После простоя очередь отдаёт старые heartbeat: они не должны закрывать FR-7 раньше, чем PFT реально ожившего.
    """
    return now - sent_at <= timeout


def heartbeat_time(sent_at: datetime, received_at: datetime) -> datetime:
    """Время heartbeat для учёта: не позже момента приёма, чтобы часы PFT «из будущего» не скрыли обрыв связи."""
    return min(sent_at, received_at)


def silence_opening_allowed(state: PftLinkState, link_lost: bool, now: datetime) -> bool:
    """Можно ли сейчас открывать FR-8 и FR-9.

    Нельзя, пока активен FR-7 — связи с PFT нет (FR-15: каскад «молчат все трекеры» при обрыве не нужен), и пока
    идёт пауза после восстановления связи или старта (AGENTS 4, п. 25). Смотрим на само условие, а не на статус
    алерта: FR-7, который кто-то взял в работу и не закрыл, не должен навсегда выключить контроль трекеров.
    Закрывать алерты молчания можно всегда.
    """
    if link_lost:
        return False
    return state.silence_grace_until is None or now >= state.silence_grace_until


def grace_after(current: datetime | None, now: datetime, grace: timedelta) -> datetime:
    """Новый конец паузы: продлеваем, но никогда не укорачиваем уже назначенную паузу."""
    candidate = now + grace
    if current is not None and current > candidate:
        return current
    return candidate
