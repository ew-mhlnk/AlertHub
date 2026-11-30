"""Отправка уведомлений поверх подделок: назначения, очередь канала, повторы, резерв, TECH-DELIVERY, сводки.

ТЗ 9, этап 3; FR-30, FR-50…FR-53; AGENTS 3, п. 10; AGENTS 4, п. 26.
"""

from dataclasses import replace
from datetime import timedelta

from alert_hub.application.ports.notification_channel import DeliveryResult
from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.domain.alerts.statuses import AlertStatus
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.delivery import DeliveryStatus
from alert_hub.domain.notifications.digest import DigestPolicy
from helpers.ingestion_fakes import NOW
from helpers.notification_fakes import NOTIFICATION_PARAMETERS, FixedNotificationParameters
from helpers.notification_stack import PERMANENT, TEMPORARY, URL_BASE, NotificationScene

MAIL, TG, TO = Channel.MAIL, Channel.TELEGRAM, Channel.TRUCKOFFICE


async def test_one_assignment_and_one_send_job_per_recipient_channel() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", "boris", telegram="tg")
    scene.rule(MAIL, TG)
    alert = await scene.open_alert()
    assignments = scene.assignments(alert.id)
    assert len(assignments) == 2 and all(item.sla_deadline == NOW + timedelta(seconds=900) for item in assignments)
    channels = sorted(job["channel"] for job in scene.pending_jobs())
    assert channels == ["mail", "mail", "telegram", "telegram"]


async def test_alert_without_recipients_is_journaled() -> None:
    scene = NotificationScene()
    scene.notifications.role_members[RecipientRole.DISPATCHER] = []
    scene.rule(MAIL)
    alert = await scene.open_alert()
    assert scene.assignments(alert.id) == []
    assert "no_recipients" in scene.events(alert.id)


async def test_mail_gets_one_time_link_and_alert_becomes_notified() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(MAIL)
    alert = await scene.open_alert()
    assert await scene.run_channel(TG) == 0  # очередь другого канала эту задачу не берёт (FR-50)
    assert await scene.run_channel(MAIL) == 1
    [sent] = scene.channels[MAIL].sent
    assert sent.address == "anna@example.test"
    assert sent.reaction_url == f"{URL_BASE}{scene.tokens.issued[0]}"
    assert sent.reaction_url in sent.text
    assert scene.alert(alert.id).status is AlertStatus.NOTIFIED
    [record] = scene.notifications.deliveries
    assert (record.status, record.attempt, record.address_masked) == (DeliveryStatus.DELIVERED, 1, "an***@example.test")
    assert scene.notifications.links  # в БД — только хэш токена
    assert scene.tokens.issued[0] not in scene.notifications.links


async def test_messenger_gets_buttons_without_link() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", telegram="tg")
    scene.rule(TG)
    await scene.open_alert()
    await scene.run_channel(TG)
    [sent] = scene.channels[TG].sent
    assert sent.address == "tg-anna" and sent.reaction_url is None
    assert sent.reactions[0] == "acknowledged"  # кнопки рисует адаптер канала из допустимых реакций


async def test_temporary_failure_is_retried_later_by_new_job() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(MAIL)
    alert = await scene.open_alert()
    scene.channels[MAIL].results = [TEMPORARY]
    await scene.run_channel(MAIL)
    assert scene.alert(alert.id).status is AlertStatus.CREATED
    [retry] = scene.store.jobs_of(JobKind.SEND_NOTIFICATION)[1:]  # первая задача выполнена, вторая — повтор
    assert retry.status == "pending"
    assert retry.job.run_at == NOW + timedelta(seconds=10)
    assert retry.job.arguments["attempt"] == "2"
    assert await scene.run_channel(MAIL) == 0  # пауза ещё не прошла
    scene.make_due()
    await scene.run_channel(MAIL)
    statuses = [(item.attempt, item.status) for item in scene.notifications.deliveries]
    assert statuses == [(1, DeliveryStatus.TEMPORARY_FAILURE), (2, DeliveryStatus.DELIVERED)]
    assert scene.alert(alert.id).status is AlertStatus.NOTIFIED


async def test_permanent_failure_switches_to_fallback_channel() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", truckoffice="d")
    scene.rule(TO, fallback=MAIL)
    await scene.open_alert()
    scene.channels[TO].results = [PERMANENT]
    await scene.run_channel(TO)
    await scene.run_channel(MAIL)
    journal = [(item.channel, item.status, item.is_fallback) for item in scene.notifications.deliveries]
    assert journal == [(TO, DeliveryStatus.PERMANENT_FAILURE, False), (MAIL, DeliveryStatus.DELIVERED, True)]


async def test_missing_address_fails_permanently_and_uses_fallback() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna")  # нет ID TruckOffice
    scene.rule(TO, fallback=MAIL)
    await scene.open_alert()
    await scene.run_channel(TO)
    assert scene.channels[TO].sent == []
    first = scene.notifications.deliveries[0]
    assert (first.status, first.error, first.address_masked) == (DeliveryStatus.PERMANENT_FAILURE, "no_address", None)
    assert [job["channel"] for job in scene.pending_jobs()] == ["mail"]


async def test_all_channels_failed_raises_tech_delivery() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", telegram="tg")
    scene.rule(TG, fallback=MAIL)
    alert = await scene.open_alert()
    scene.channels[TG].results = [PERMANENT]
    scene.channels[MAIL].results = [PERMANENT]
    await scene.run_channel(TG)
    await scene.run_channel(MAIL)
    assert "delivery_failed" in scene.events(alert.id)
    [technical] = scene.store.rules.alerts_of("TECH-DELIVERY")
    assert technical.status is AlertStatus.CREATED


async def test_delivery_by_other_channel_stops_chain_without_tech_alert() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna", telegram="tg")
    scene.rule(MAIL, TG, fallback=MAIL)
    await scene.open_alert()
    scene.channels[MAIL].results = [PERMANENT]
    await scene.run_channel(TG)
    await scene.run_channel(MAIL)
    assert scene.pending_jobs() == []
    assert scene.store.rules.alerts_of("TECH-DELIVERY") == []


async def test_template_missing_is_permanent_failure() -> None:
    scene = NotificationScene()
    scene.notifications.templates.clear()
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(MAIL)
    await scene.open_alert()
    await scene.run_channel(MAIL)
    assert scene.notifications.deliveries[0].error == "no_template"


def _digest_scene(threshold: int = 1) -> NotificationScene:
    digest = DigestPolicy(timedelta(minutes=10), threshold)
    scene = NotificationScene(parameters=FixedNotificationParameters(replace(NOTIFICATION_PARAMETERS, digest=digest)))
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(MAIL)
    return scene


async def test_alert_storm_goes_to_one_digest() -> None:
    scene = _digest_scene()
    first = await scene.open_alert()
    await scene.run_channel(MAIL)
    second, third = await scene.open_alert(), await scene.open_alert()
    await scene.run_channel(MAIL)
    assert len(scene.channels[MAIL].sent) == 1  # второй и третий ждут сводку
    digested = [item for item in scene.notifications.deliveries if item.status is DeliveryStatus.DIGESTED]
    assert len(digested) == 2
    [digest_job] = scene.pending_jobs()
    assert digest_job["scope"] == "digest"
    scene.make_due()
    await scene.run_channel(MAIL)
    digest = scene.channels[MAIL].sent[1]
    assert digest.text.startswith("2\n") and digest.text.count(URL_BASE) == 2
    assert scene.alert(second.id).status is AlertStatus.NOTIFIED
    assert scene.alert(third.id).status is AlertStatus.NOTIFIED
    assert scene.alert(first.id).status is AlertStatus.NOTIFIED


async def test_types_without_digest_are_always_sent_separately() -> None:
    scene = _digest_scene()
    await scene.open_alert(digest=False)
    await scene.open_alert(digest=False)
    await scene.run_channel(MAIL)
    await scene.run_channel(MAIL)
    assert len(scene.channels[MAIL].sent) == 2


async def test_digest_temporary_failure_is_retried_with_same_alerts() -> None:
    scene = _digest_scene()
    await scene.open_alert()
    await scene.run_channel(MAIL)
    await scene.open_alert()
    await scene.run_channel(MAIL)
    scene.make_due()
    scene.channels[MAIL].results = [DeliveryResult(DeliveryStatus.TEMPORARY_FAILURE, "smtp_421")]
    await scene.run_channel(MAIL)
    [retry] = scene.pending_jobs()
    assert (retry["scope"], retry["attempt"]) == ("digest", "2") and retry["assignments"]
    scene.make_due()
    await scene.run_channel(MAIL)
    assert scene.notifications.deliveries[-1].status is DeliveryStatus.DELIVERED
    assert scene.pending_jobs() == []


async def test_closed_alert_is_not_sent() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(MAIL)
    alert = await scene.open_alert()
    scene.alert(alert.id).status = AlertStatus.AUTO_RESOLVED
    await scene.run_channel(MAIL)
    assert scene.channels[MAIL].sent == [] and scene.notifications.deliveries == []
