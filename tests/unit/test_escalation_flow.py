"""Эскалация по получателю поверх подделок: таймер SLA, help_requested, общий отказ, повторный запуск.

ТЗ 9, этап 4; FR-40, FR-41, FR-43; AGENTS 4, пп. 5, 11; NFR-4, NFR-5.
"""

from datetime import timedelta

from alert_hub.application.ports.scheduled_jobs import JobKind
from alert_hub.application.use_cases.reassign_assignment import reassign
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, Reaction
from alert_hub.domain.models.enums import Channel, RecipientRole
from helpers.escalation_stack import SLA_SEC, EscalationScene
from helpers.ingestion_fakes import NOW

MAIL = Channel.MAIL


async def _notified_scene(*people: tuple[str, ...]) -> tuple[EscalationScene, object]:
    scene = EscalationScene()
    scene.ladder(*people)
    alert = await scene.open_escalating()
    await scene.run_channel(MAIL)  # первый уровень получил письмо: алерт notified
    return scene, alert


async def test_sla_timer_is_stored_as_job_with_deadline() -> None:
    scene = EscalationScene()
    scene.ladder(("driver",), ("manager",))
    alert = await scene.open_escalating()
    [driver] = scene.by_level(alert.id, 0)
    [timer] = scene.store.jobs_of(JobKind.ESCALATION)
    assert timer.job.run_at == driver.sla_deadline == NOW + timedelta(seconds=SLA_SEC)
    assert timer.job.dedup_key == f"escalation:{driver.id}"
    assert await scene.run_timers() == 0  # 15 минут ещё не прошли


async def test_driver_silent_for_sla_escalates_to_manager() -> None:
    scene, alert = await _notified_scene(("driver",), ("manager",), ("dispatcher",))
    scene.make_due()
    assert await scene.run_timers() == 1
    [driver] = scene.by_level(alert.id, 0)
    [manager] = scene.by_level(alert.id, 1)
    assert driver.status is AssignmentStatus.TIMED_OUT and driver.escalated_at == NOW
    assert manager.status is AssignmentStatus.PENDING and manager.role is RecipientRole.SECURITY
    assert scene.alert(alert.id).status is AlertStatus.ESCALATED
    assert scene.events(alert.id)[-2:] == ["sla_expired", "escalated"]
    assert [job["assignment_id"] for job in scene.pending_timers()] == [str(manager.id)]
    await scene.run_channel(MAIL)
    assert [item.address for item in scene.channels[MAIL].sent] == ["driver@example.test", "manager@example.test"]


async def test_whole_ladder_then_exhausted() -> None:
    scene, alert = await _notified_scene(("driver",), ("manager",))
    scene.make_due()
    await scene.run_timers()
    scene.make_due()
    await scene.run_timers()
    assert [item.status for item in scene.assignments(alert.id)] == [AssignmentStatus.TIMED_OUT] * 2
    assert scene.events(alert.id)[-2:] == ["sla_expired", "escalation_exhausted"]
    assert scene.pending_timers() == []


async def test_reaction_before_sla_cancels_timer() -> None:
    scene, alert = await _notified_scene(("driver",), ("manager",))
    [driver] = scene.by_level(alert.id, 0)
    await scene.react(driver, Reaction.ACKNOWLEDGED)
    assert scene.pending_timers() == []
    scene.make_due()
    assert await scene.run_timers() == 0
    assert scene.by_level(alert.id, 1) == []


async def test_timer_that_fires_after_reaction_does_nothing() -> None:
    """Таймер уже взят воркером, а водитель успел ответить: под блокировкой алерта видно реакцию."""
    scene, alert = await _notified_scene(("driver",), ("manager",))
    scene.make_due()
    [timer] = scene.store.jobs_of(JobKind.ESCALATION)
    [driver] = scene.by_level(alert.id, 0)
    await scene.react(driver, Reaction.ACKNOWLEDGED)
    timer.status = "pending"  # отмена опоздала: задача уже была в работе
    assert await scene.run_timers() == 1
    assert scene.by_level(alert.id, 1) == []
    assert scene.by_level(alert.id, 0)[0].status is AssignmentStatus.ACKNOWLEDGED


async def test_same_timer_twice_adds_level_once() -> None:
    """Реплика упала после эскалации, аренда истекла, таймер взяли снова (NFR-4)."""
    scene, alert = await _notified_scene(("driver",), ("manager",))
    scene.make_due()
    await scene.run_timers()
    [timer] = scene.store.jobs_of(JobKind.ESCALATION)[:1]
    timer.status = "pending"
    assert await scene.run_timers() == 1
    assert len(scene.by_level(alert.id, 1)) == 1
    assert scene.events(alert.id).count("escalated") == 1


async def test_help_requested_escalates_at_once_and_keeps_driver_in_work() -> None:
    scene, alert = await _notified_scene(("driver",), ("manager",))
    [driver] = scene.by_level(alert.id, 0)
    await scene.react(driver, Reaction.HELP_REQUESTED)
    [manager] = scene.by_level(alert.id, 1)
    assert scene.by_level(alert.id, 0)[0].status is AssignmentStatus.PENDING
    assert manager.sla_deadline == NOW + timedelta(seconds=SLA_SEC)
    assert scene.events(alert.id)[-2:] == ["reaction", "escalated"]
    # Таймер водителя остаётся: SLA истечёт, но второй раз менеджера не добавят.
    scene.make_due()
    await scene.run_timers()
    assert scene.by_level(alert.id, 0)[0].status is AssignmentStatus.TIMED_OUT
    assert len(scene.by_level(alert.id, 1)) == 1
    assert scene.by_level(alert.id, 2) == []


async def test_one_rejection_of_two_required_does_not_escalate() -> None:
    scene, alert = await _notified_scene(("anna", "boris"), ("manager",))
    anna, boris = scene.by_level(alert.id, 0)
    await scene.react(anna, Reaction.REJECTED)
    assert scene.by_level(alert.id, 1) == []
    await scene.react(boris, Reaction.REJECTED)
    [manager] = scene.by_level(alert.id, 1)
    assert manager.status is AssignmentStatus.PENDING
    assert scene.alert(alert.id).status is AlertStatus.ESCALATED


async def test_rejected_by_all_on_top_level_goes_to_admin() -> None:
    scene, alert = await _notified_scene(("driver",))
    admin = scene.notifications.role_members[RecipientRole.ADMIN][0]
    [driver] = scene.by_level(alert.id, 0)
    await scene.react(driver, Reaction.REJECTED)
    [assigned] = scene.by_level(alert.id, 1)
    assert (assigned.employee_id, assigned.role, assigned.required) == (admin, RecipientRole.ADMIN, True)
    assert assigned.channels == (MAIL,) and assigned.sla_sec == SLA_SEC


async def test_reassigned_recipient_gets_own_timer() -> None:
    scene, alert = await _notified_scene(("driver", "spare"), ("manager",))
    driver, spare = scene.by_level(alert.id, 0)
    await scene.react(spare, Reaction.REJECTED)  # не моя зона: таймер spare отменён
    newcomer = scene.notifications.add_employee("newcomer", email="newcomer@example.test")
    timers_before = len(scene.pending_timers())
    async with scene.store.unit_of_work() as store:
        created = await reassign(store, driver, newcomer, NOW)
        await store.commit()
    assert len(scene.pending_timers()) == timers_before + 1
    assert scene.pending_timers()[-1]["assignment_id"] == str(created.id)
