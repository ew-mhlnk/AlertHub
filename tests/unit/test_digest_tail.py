"""Хвост сводки (AGENTS 4, п. 26): алерты, отложенные, пока сводка ждала повтора, не теряются.

Пока задача сводки ждёт повтора или выполняется, её dedup_key занят: новый отложенный алерт не может поставить
свою сводку. Завершая сводку, обработчик сам ставит следующую для тех, кто остался ждать.
"""

from dataclasses import replace
from datetime import timedelta

from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.delivery import DeliveryStatus
from alert_hub.domain.notifications.digest import DigestPolicy
from helpers.notification_fakes import NOTIFICATION_PARAMETERS, FixedNotificationParameters
from helpers.notification_stack import TEMPORARY, NotificationScene

MAIL = Channel.MAIL


def _digest_scene() -> NotificationScene:
    digest = DigestPolicy(timedelta(minutes=10), 1)
    scene = NotificationScene(parameters=FixedNotificationParameters(replace(NOTIFICATION_PARAMETERS, digest=digest)))
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(MAIL)
    return scene


async def _digest_waiting_for_retry(scene: NotificationScene) -> None:
    """Первый алерт ушёл сразу, второй — в сводку, а сводка получила временный сбой и ждёт повтора."""
    await scene.open_alert()
    await scene.run_channel(MAIL)
    await scene.open_alert()
    await scene.run_channel(MAIL)
    scene.make_due()
    scene.channels[MAIL].results = [TEMPORARY]
    await scene.run_channel(MAIL)
    [retry] = scene.pending_jobs()
    assert retry["attempt"] == "2"


def _status_of(scene: NotificationScene, alert_id: object) -> list[DeliveryStatus]:
    assignments = {item.id for item in scene.assignments(alert_id)}  # type: ignore[arg-type]
    return [item.status for item in scene.notifications.deliveries if item.assignment_id in assignments]


async def test_alert_digested_during_retry_gets_next_digest() -> None:
    scene = _digest_scene()
    await _digest_waiting_for_retry(scene)
    late = await scene.open_alert()
    await scene.run_channel(MAIL)  # отложен в сводку, но своя сводка не встала: ключ занят повтором
    assert _status_of(scene, late.id) == [DeliveryStatus.DIGESTED]
    assert len(scene.pending_jobs()) == 1
    scene.make_due()
    await scene.run_channel(MAIL)  # повтор доставил старый состав и поставил сводку для хвоста
    [tail] = scene.pending_jobs()
    assert (tail["scope"], tail["attempt"], tail["assignments"]) == ("digest", "1", "")
    await scene.run_channel(MAIL)
    assert _status_of(scene, late.id) == [DeliveryStatus.DIGESTED, DeliveryStatus.DELIVERED]
    assert scene.alert(late.id).status is AlertStatus.NOTIFIED
    assert scene.pending_jobs() == []


async def test_tail_survives_when_retried_alerts_are_closed() -> None:
    scene = _digest_scene()
    await _digest_waiting_for_retry(scene)
    for alert in scene.store.rules.alerts:
        alert.status = AlertStatus.AUTO_RESOLVED  # состав повтора закрылся, пока сводка ждала
    late = await scene.open_alert()
    await scene.run_channel(MAIL)
    scene.make_due()
    await scene.run_channel(MAIL)  # отправлять из старого состава нечего, но хвост ждёт
    [tail] = scene.pending_jobs()
    assert tail["assignments"] == ""
    await scene.run_channel(MAIL)
    assert _status_of(scene, late.id)[-1] is DeliveryStatus.DELIVERED


async def test_no_tail_no_extra_digest() -> None:
    scene = _digest_scene()
    await _digest_waiting_for_retry(scene)
    scene.make_due()
    await scene.run_channel(MAIL)
    assert scene.pending_jobs() == []


async def _commits_for_digest_of(size: int) -> int:
    scene = _digest_scene()
    await scene.open_alert()
    await scene.run_channel(MAIL)
    for _ in range(size):
        await scene.open_alert()
    await scene.run_channel(MAIL)
    scene.make_due()
    before = scene.store.commits
    await scene.run_channel(MAIL)
    assert len(scene.channels[MAIL].sent) == 2
    return scene.store.commits - before


async def test_digest_result_is_recorded_in_one_transaction() -> None:
    # Итог по всем алертам сводки — один коммит: число транзакций не растёт с размером сводки.
    assert await _commits_for_digest_of(5) == await _commits_for_digest_of(2)
