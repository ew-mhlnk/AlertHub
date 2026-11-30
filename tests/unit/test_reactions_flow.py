"""Реакции получателей поверх подделок: политики закрытия, ссылки, кнопки, REST, переназначение, ручное закрытие.

ТЗ 9, этап 3 (приёмка): алерт с тремя обязательными получателями не закрывается, пока не отреагируют все трое;
реакция по ссылке срабатывает ровно один раз. FR-31…FR-35; AGENTS 4, пп. 10, 17, 21.
"""

from uuid import UUID, uuid4

import pytest

from alert_hub.application.ports.callers import Caller
from alert_hub.application.use_cases.close_alert_manually import ManualClose
from alert_hub.application.use_cases.react_via_api import ApiReaction, EmployeeRef
from alert_hub.application.use_cases.react_via_link import LinkReaction
from alert_hub.application.use_cases.react_via_messenger import MessengerReaction
from alert_hub.domain.alerts.errors import (
    AlertAlreadyClosedError,
    AlertNotFoundError,
    IdentitySystemMismatchError,
    InvalidReactionTransitionError,
    NotRecipientError,
    ReactionLinkGoneError,
    ReassignTargetError,
)
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, ClosingPolicy, Reaction, Resolution
from alert_hub.domain.journal.timeline import Actor, ActorType
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import Channel, IdentitySystem, RecipientRole
from helpers.notification_stack import NotificationScene

MAIL, TG = Channel.MAIL, Channel.TELEGRAM
OPERATOR = Actor(ActorType.USER, "operator-1")


async def _mailed(scene: NotificationScene, policy: ClosingPolicy, *names: str) -> tuple[Alert, list[str]]:
    """Алерт разослан по почте; токены ссылок — в порядке получателей."""
    scene.recipients(RecipientRole.DISPATCHER, *names, telegram="tg")
    scene.rule(MAIL)
    alert = await scene.open_alert(policy)
    await scene.run_channel(MAIL)
    return alert, list(scene.tokens.issued)


async def test_acceptance_three_required_recipients_close_alert_only_together() -> None:
    scene = NotificationScene()
    alert, tokens = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna", "boris", "vera")
    react = scene.services().react_via_link.execute
    next_steps = []
    for token in tokens:
        accepted = await react(LinkReaction(token, Reaction.ACKNOWLEDGED))
        assert accepted.outcome.alert_status is AlertStatus.ACKNOWLEDGED and accepted.next_token
        next_steps.append(accepted.next_token)
    for done, token in enumerate(next_steps, start=1):
        resolved = await react(LinkReaction(token, Reaction.RESOLVED))
        assert resolved.next_token is None  # получатель в конечном статусе — следующего шага нет
        expected = AlertStatus.RESOLVED if done == len(tokens) else AlertStatus.ACKNOWLEDGED
        assert resolved.outcome.alert_status is expected, f"после {done} из 3 решений"
    closed = scene.alert(alert.id)
    assert closed.resolution is Resolution.POLICY
    assert scene.events(alert.id).count("reaction") == 6
    assert scene.events(alert.id)[-1] == "resolved_by_policy"


async def test_policy_any_closes_with_first_resolution() -> None:
    scene = NotificationScene()
    alert, tokens = await _mailed(scene, ClosingPolicy.ANY, "anna", "boris")
    react = scene.services().react_via_link.execute
    accepted = await react(LinkReaction(tokens[1], Reaction.ACKNOWLEDGED))
    assert accepted.next_token is not None
    resolved = await react(LinkReaction(accepted.next_token, Reaction.RESOLVED))
    assert resolved.outcome.alert_status is AlertStatus.RESOLVED and resolved.next_token is None
    assert scene.alert(alert.id).resolution is Resolution.POLICY


async def test_acceptance_link_reaction_works_exactly_once() -> None:
    scene = NotificationScene()
    alert, [token] = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna")
    services = scene.services()
    card = await services.show_link.execute(token)  # просмотр карточки ссылку не тратит
    assert card.alert_type_code == alert.type_code and Reaction.ACKNOWLEDGED in card.allowed_reactions
    accepted = await services.react_via_link.execute(LinkReaction(token, Reaction.ACKNOWLEDGED))
    assert accepted.next_token not in (None, token)
    with pytest.raises(ReactionLinkGoneError):
        await services.react_via_link.execute(LinkReaction(token, Reaction.RESOLVED))
    with pytest.raises(ReactionLinkGoneError):
        await services.show_link.execute(token)
    [assignment] = scene.assignments(alert.id)
    assert assignment.status is AssignmentStatus.ACKNOWLEDGED


async def test_unknown_link_is_not_found() -> None:
    scene = NotificationScene()
    with pytest.raises(AlertNotFoundError):
        await scene.services().react_via_link.execute(LinkReaction("forged", Reaction.ACKNOWLEDGED))


async def test_failed_reaction_keeps_link_usable() -> None:
    scene = NotificationScene()
    _, [token] = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna")
    services = scene.services()
    with pytest.raises(InvalidReactionTransitionError):
        await services.react_via_link.execute(LinkReaction(token, Reaction.REASSIGNED))
    rejected = await services.react_via_link.execute(LinkReaction(token, Reaction.REJECTED))
    assert rejected.outcome.assignment_status is AssignmentStatus.REJECTED


async def test_help_request_keeps_status_and_is_journaled() -> None:
    scene = NotificationScene()
    alert, [token] = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna")
    helped = await scene.services().react_via_link.execute(LinkReaction(token, Reaction.HELP_REQUESTED, "нужна помощь"))
    assert helped.outcome.assignment_status is AssignmentStatus.PENDING
    assert helped.next_token is not None
    # С этапа 4 help_requested сразу эскалирует (FR-43); в матрице теста один уровень — выше некуда.
    assert scene.events(alert.id)[-2:] == ["reaction", "escalation_exhausted"]


async def test_messenger_button_accepted_only_from_recipient() -> None:
    scene = NotificationScene()
    alert, _ = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna", "boris")
    anna, _boris = scene.assignments(alert.id)
    services = scene.services()
    forwarded = MessengerReaction(IdentitySystem.TELEGRAM, "tg-boris", anna.id, Reaction.ACKNOWLEDGED)
    with pytest.raises(NotRecipientError):
        await services.react_via_messenger.execute(forwarded)
    with pytest.raises(NotRecipientError):
        await services.react_via_messenger.execute(
            MessengerReaction(IdentitySystem.EMAIL, "anna@example.test", anna.id, Reaction.ACKNOWLEDGED)
        )
    own = MessengerReaction(IdentitySystem.TELEGRAM, "tg-anna", anna.id, Reaction.ACKNOWLEDGED)
    outcome = await services.react_via_messenger.execute(own)
    assert outcome.assignment_status is AssignmentStatus.ACKNOWLEDGED


def _api_reaction(scene: NotificationScene, alert_id: UUID, external_id: str, **changes: object) -> ApiReaction:
    caller = Caller(Actor(ActorType.API_CLIENT, "bot"), IdentitySystem.TELEGRAM)
    reaction = changes.pop("reaction", Reaction.ACKNOWLEDGED)
    ref = EmployeeRef(IdentitySystem.TELEGRAM, external_id)
    return ApiReaction(alert_id, ref, reaction, caller, **changes)  # type: ignore[arg-type]


async def test_api_reaction_and_its_checks() -> None:
    scene = NotificationScene()
    alert, _ = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna")
    react = scene.services().react_via_api
    with pytest.raises(NotRecipientError):
        await react.execute(_api_reaction(scene, alert.id, "tg-stranger"))
    foreign = _api_reaction(scene, alert.id, "tg-anna")
    with pytest.raises(IdentitySystemMismatchError):
        await react.execute(ApiReaction(alert.id, EmployeeRef(IdentitySystem.VIBER, "v"), Reaction.ACKNOWLEDGED,
                                        foreign.caller))  # fmt: skip
    with pytest.raises(AlertNotFoundError):
        await react.execute(_api_reaction(scene, uuid4(), "tg-anna"))
    outcome = await react.execute(foreign)
    assert outcome.alert_status is AlertStatus.ACKNOWLEDGED


async def test_reassign_creates_new_assignment_and_sends_to_new_recipient() -> None:
    scene = NotificationScene()
    alert, _ = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna")
    scene.notifications.add_employee("gleb", (IdentitySystem.TELEGRAM, "tg-gleb"), email="gleb@example.test")
    react = scene.services().react_via_api
    with pytest.raises(ReassignTargetError):
        await react.execute(_api_reaction(scene, alert.id, "tg-anna", reaction=Reaction.REASSIGNED))
    with pytest.raises(ReassignTargetError):
        await react.execute(_api_reaction(scene, alert.id, "tg-anna", reaction=Reaction.REASSIGNED,
                                          reassign_to=EmployeeRef(IdentitySystem.TELEGRAM, "tg-anna")))  # fmt: skip
    target = EmployeeRef(IdentitySystem.TELEGRAM, "tg-gleb")
    outcome = await react.execute(_api_reaction(scene, alert.id, "tg-anna", reaction=Reaction.REASSIGNED,
                                                reassign_to=target))  # fmt: skip
    old, new = scene.assignments(alert.id)
    assert old.status is AssignmentStatus.REASSIGNED and outcome.new_assignment_id == new.id
    assert new.reassigned_from_id == old.id and new.status is AssignmentStatus.PENDING
    await scene.run_channel(MAIL)
    assert scene.channels[MAIL].sent[-1].address == "gleb@example.test"


async def test_reaction_on_closed_alert_is_rejected() -> None:
    scene = NotificationScene()
    alert, [token] = await _mailed(scene, ClosingPolicy.ALL_REQUIRED, "anna")
    scene.alert(alert.id).status = AlertStatus.AUTO_RESOLVED
    with pytest.raises(AlertAlreadyClosedError):
        await scene.services().react_via_link.execute(LinkReaction(token, Reaction.RESOLVED))


async def test_manual_close_is_audited_and_cancels_pending_sends() -> None:
    scene = NotificationScene()
    scene.recipients(RecipientRole.DISPATCHER, "anna")
    scene.rule(MAIL)
    alert = await scene.open_alert()
    close = scene.services().close_alert
    closed = await close.execute(ManualClose(alert.id, OPERATOR, "ложное срабатывание"))
    assert (closed.alert.status, closed.alert.resolution) == (AlertStatus.RESOLVED, Resolution.MANUAL)
    [audit] = scene.notifications.audit
    assert (audit.action, audit.reason) == ("alert.close", "ложное срабатывание")
    assert scene.pending_jobs() == []
    with pytest.raises(AlertAlreadyClosedError):
        await close.execute(ManualClose(alert.id, OPERATOR, "ещё раз"))
    with pytest.raises(AlertNotFoundError):
        await close.execute(ManualClose(uuid4(), OPERATOR, "нет такого"))
