"""Приёмка этапа 4 (ТЗ 9) на настоящем PostgreSQL и SMTP-заглушке.

1. Водитель не отвечает 15 минут — менеджер получает уведомление.
2. Перезапуск сервиса на 14-й минуте не ломает эскалацию на 15-й: таймер — строка scheduled_jobs (NFR-5).
3. Авто-закрытие отменяет запланированную эскалацию и шлёт тихое письмо (FR-44).
4. Две реплики воркера одновременно и повтор после падения не дают второго уровня дважды (NFR-4).

Время на 15 минут вперёд не перематывается: алерт открывается «в прошлом» (часы приложения сдвинуты назад),
и до срока таймера остаются секунды настоящего времени. Сам таймер и его выборка — без подделок.
"""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from alert_hub.adapters.channels.mail import MailChannel
from alert_hub.adapters.db.engine import build_engine
from alert_hub.adapters.db.notification_parameters import SqlNotificationParameters
from alert_hub.adapters.db.unit_of_work import SqlIngestionUnitOfWork
from alert_hub.adapters.security.hmac_tokens import HmacTokenHasher
from alert_hub.adapters.system_clock import SystemClock
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.application.use_cases.run_due_jobs import RunDueJobs
from alert_hub.config_channels import MailSettings
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.models.enums import Channel
from alert_hub.workers.notification_wiring import (
    NotificationParts,
    build_escalation_handlers,
    build_notification_handlers,
)
from channels_mock.inbox import INBOX
from channels_mock.smtp_server import start_smtp_server
from helpers.database import MigratedDatabase
from helpers.escalation_db import (
    SLA,
    ShiftedClock,
    assignment_levels,
    create_ladder,
    open_ladder_alert,
    timer_attempts,
    timer_statuses,
    unit_of_work_for,
)
from helpers.ingestion_stack import TEST_SECURITY

LEFT_BEFORE_DEADLINE = timedelta(seconds=2)
"""Алерт открыт «14 минут 58 секунд назад»: до таймера водителя — 2 секунды настоящего времени."""


@pytest.fixture
async def engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    built = _new_engine(test_database)
    yield built
    await built.dispose()


def _new_engine(database: MigratedDatabase) -> AsyncEngine:
    return build_engine(database.app_url.replace("postgresql://", "postgresql+asyncpg://"))


@pytest.fixture
async def smtp_port() -> AsyncIterator[int]:
    INBOX.clear("mail")
    server = await start_smtp_server("127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()
    INBOX.clear("mail")


def _timers(engine: AsyncEngine, worker: str) -> RunDueJobs:
    """Цикл таймеров эскалации, как в воркере: свои транзакции и свой worker_id (реплика)."""
    clock = SystemClock()

    def unit_of_work() -> SqlIngestionUnitOfWork:
        return unit_of_work_for(engine, worker)

    return RunDueJobs(unit_of_work, build_escalation_handlers(unit_of_work, clock), clock)


async def _send_mail(engine: AsyncEngine, smtp_port: int) -> int:
    def unit_of_work() -> SqlIngestionUnitOfWork:
        return unit_of_work_for(engine, "test-notifier")

    mail = MailChannel(MailSettings("127.0.0.1", smtp_port, "alerthub@test"), timeout_sec=5)
    tokens = HmacTokenHasher(TEST_SECURITY.hash_key)
    parts = NotificationParts(unit_of_work, {Channel.MAIL: mail}, SqlNotificationParameters(engine, 0.0), tokens,
                              SystemClock(), "http://console.test/r/")  # fmt: skip
    runner = RunDueJobs(unit_of_work, build_notification_handlers(parts), SystemClock(), {"channel": "mail"})
    return await runner.execute(50)


def _letters_to(email: str) -> list[dict[str, object]]:
    return [letter for letter in INBOX.messages["mail"] if letter["to"][0] == email]  # type: ignore[index]


async def test_restart_at_minute_14_does_not_break_escalation_at_minute_15(
    test_database: MigratedDatabase, smtp_port: int, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    ladder = await create_ladder(owner)
    first_engine = _new_engine(test_database)
    alert_id = await open_ladder_alert(first_engine, ladder, ShiftedClock(SLA - LEFT_BEFORE_DEADLINE))
    await _send_mail(first_engine, smtp_port)
    assert len(_letters_to(ladder.driver)) == 1
    await _timers(first_engine, "replica-a").execute(10)  # 14-я минута: таймер водителя ещё не наступил
    assert await assignment_levels(app, alert_id) == [(0, "pending")]
    assert await timer_statuses(app, alert_id) == ["pending"]
    await first_engine.dispose()  # «рестарт»: процесс и все его соединения ушли, памяти нет

    restarted = _new_engine(test_database)
    try:
        await asyncio.sleep(LEFT_BEFORE_DEADLINE.total_seconds() + 0.5)  # наступила 15-я минута
        assert await _timers(restarted, "replica-b").execute(10) >= 1
        assert await _send_mail(restarted, smtp_port) >= 1
    finally:
        await restarted.dispose()
    assert len(_letters_to(ladder.manager)) == 1
    assert await assignment_levels(app, alert_id) == [(0, "timed_out"), (1, "pending")]
    assert await app.fetchval("SELECT status FROM alerts WHERE id = $1", alert_id) == "escalated"
    events = await app.fetch("SELECT event FROM alert_timeline WHERE alert_id = $1 ORDER BY recorded_at", alert_id)
    assert [row["event"] for row in events][-2:] == ["sla_expired", "escalated"]
    assert await timer_statuses(app, alert_id) == ["done", "pending"]  # у менеджера — свой таймер на +15 минут


async def test_auto_close_cancels_planned_escalation_and_mails_quietly(
    engine: AsyncEngine, smtp_port: int, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    ladder = await create_ladder(owner)
    alert_id = await open_ladder_alert(engine, ladder, ShiftedClock(SLA - LEFT_BEFORE_DEADLINE))
    await _send_mail(engine, smtp_port)
    clock = SystemClock()
    async with unit_of_work_for(engine, "test-rules") as store:
        alert = await store.alerts.lock(alert_id)
        assert alert is not None
        change = AlertChange(alert, AlertEvent.AUTO_RESOLVED, clock.now(), (("reason", "back_to_normal"),))
        await RecordAlertEvent(clock).execute(store, change)
        await store.commit()
    assert await timer_statuses(app, alert_id) == ["cancelled"]
    await asyncio.sleep(LEFT_BEFORE_DEADLINE.total_seconds() + 0.5)
    await _timers(engine, "replica-a").execute(10)  # срок прошёл, но отменённый таймер не срабатывает
    assert await timer_statuses(app, alert_id) == ["cancelled"]
    await _send_mail(engine, smtp_port)
    first, quiet = _letters_to(ladder.driver)
    assert "закрыт автоматически" in str(quiet["subject"]) and "/r/" not in str(quiet["text"])
    assert _letters_to(ladder.manager) == []
    assert await assignment_levels(app, alert_id) == [(0, "pending")]


async def test_two_replicas_and_lease_retry_escalate_once(
    engine: AsyncEngine, app: asyncpg.Connection, owner: asyncpg.Connection
) -> None:
    ladder = await create_ladder(owner)
    alert_id = await open_ladder_alert(engine, ladder, ShiftedClock(SLA + timedelta(seconds=1)))
    await asyncio.gather(_timers(engine, "replica-a").execute(10), _timers(engine, "replica-b").execute(10))
    assert await timer_attempts(app, alert_id) == [1, 0]  # SKIP LOCKED: таймер водителя взяла одна реплика
    # Реплика «упала» после коммита эскалации, но до отметки задачи: аренда истекла, таймер берут снова.
    await owner.execute(
        "UPDATE scheduled_jobs SET status = 'running', locked_until = now() - interval '1 second' "
        "WHERE kind = 'escalation' AND status = 'done' AND arguments ->> 'assignment_id' IN "
        "(SELECT id::text FROM alert_assignments WHERE alert_id = $1)",
        alert_id,
    )
    await _timers(engine, "replica-c").execute(10)
    assert await timer_attempts(app, alert_id) == [2, 0]  # взят повторно, у менеджера — свой новый таймер
    assert await assignment_levels(app, alert_id) == [(0, "timed_out"), (1, "pending")]
    # Письмо водителю здесь не отправляли (алерт created), поэтому уровень записан как level_added (диаграмма 4.6).
    events = await app.fetch("SELECT event FROM alert_timeline WHERE alert_id = $1 ORDER BY recorded_at", alert_id)
    assert [row["event"] for row in events] == ["created", "sla_expired", "level_added"]
