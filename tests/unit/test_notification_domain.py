"""Доменные правила уведомлений: план назначений, повторы и резерв, сводки, шаблоны, адреса (FR-30…FR-53)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.reaction_effect import alert_events_after_reaction
from alert_hub.domain.alerts.statuses import AlertStatus, AssignmentStatus, ClosingPolicy
from alert_hub.domain.identity.employee import Employee, ExternalIdentity
from alert_hub.domain.models.alert import Alert, AlertAssignment, CriteriaSnapshot
from alert_hub.domain.models.enums import Channel, IdentitySystem, RecipientRole, Severity
from alert_hub.domain.notifications.address_mask import mask_address
from alert_hub.domain.notifications.addressing import channel_address
from alert_hub.domain.notifications.assignment_plan import plan_assignments
from alert_hub.domain.notifications.delivery import (
    DeliveryAttempt,
    DeliveryStatus,
    NextStep,
    RetrySchedule,
    decide_next_step,
)
from alert_hub.domain.notifications.digest import DigestPolicy, should_digest
from alert_hub.domain.notifications.message_values import MessageContext, alert_message_values, digest_line
from alert_hub.domain.notifications.recipient_rule import RecipientRule, first_level_rules
from alert_hub.domain.notifications.template import (
    MessageTemplate,
    TemplateRenderError,
    render_template,
    validate_template,
)

SCHEDULE = RetrySchedule((timedelta(seconds=10), timedelta(seconds=60), timedelta(seconds=300)))
TG, MAIL, TO = Channel.TELEGRAM, Channel.MAIL, Channel.TRUCKOFFICE


def _rule(role: RecipientRole, level: int = 0, **changes: object) -> RecipientRule:
    return replace(RecipientRule("FR-1", level, role, 900, True, (TG,)), **changes)  # type: ignore[arg-type]


def test_first_level_starts_with_lowest_level_of_matrix() -> None:
    rules = [_rule(RecipientRole.MANAGER, 1), _rule(RecipientRole.DRIVER, 0), _rule(RecipientRole.DISPATCHER, 2)]
    assert [rule.role for rule in first_level_rules(rules)] == [RecipientRole.DRIVER]
    assert first_level_rules([]) == ()


def test_one_assignment_per_employee_even_in_two_roles() -> None:
    both, other = uuid4(), uuid4()
    rules = [
        _rule(RecipientRole.DRIVER, channels=(TO,), fallback_channel=TG, reaction_required=False, sla_sec=900),
        _rule(RecipientRole.MANAGER, channels=(TG, MAIL), sla_sec=600),
    ]
    planned = plan_assignments(rules, {RecipientRole.DRIVER: [both], RecipientRole.MANAGER: [both, other]})
    assert [item.employee_id for item in planned] == [both, other]
    merged = planned[0]
    assert merged.required is True and merged.sla_sec == 600
    assert merged.channels == (TO, TG, MAIL)
    assert merged.fallback_channel is None  # резерв уже среди основных каналов — толку от него нет


def _attempt(attempt: int = 1, is_fallback: bool = False, fallback: Channel | None = MAIL) -> DeliveryAttempt:
    return DeliveryAttempt(TG, attempt, is_fallback, fallback)


@pytest.mark.parametrize("status", [DeliveryStatus.DELIVERED, DeliveryStatus.DIGESTED])
def test_delivered_or_digested_needs_nothing_more(status: DeliveryStatus) -> None:
    assert decide_next_step(_attempt(), status, SCHEDULE, False).step is NextStep.DONE


def test_temporary_failure_is_retried_with_growing_pause() -> None:
    delays = [decide_next_step(_attempt(n), DeliveryStatus.TEMPORARY_FAILURE, SCHEDULE, False).delay for n in (1, 2, 3)]
    assert delays == list(SCHEDULE.delays)
    assert SCHEDULE.max_attempts == 4


def test_after_last_retry_comes_fallback_channel() -> None:
    decision = decide_next_step(_attempt(4), DeliveryStatus.TEMPORARY_FAILURE, SCHEDULE, False)
    assert (decision.step, decision.channel) == (NextStep.FALLBACK, MAIL)


def test_permanent_failure_goes_to_fallback_without_retries() -> None:
    decision = decide_next_step(_attempt(1), DeliveryStatus.PERMANENT_FAILURE, SCHEDULE, False)
    assert (decision.step, decision.channel) == (NextStep.FALLBACK, MAIL)


def test_failed_fallback_or_no_fallback_is_exhausted() -> None:
    failed = DeliveryStatus.PERMANENT_FAILURE
    assert decide_next_step(_attempt(1, is_fallback=True), failed, SCHEDULE, False).step is NextStep.EXHAUSTED
    assert decide_next_step(_attempt(1, fallback=None), failed, SCHEDULE, False).step is NextStep.EXHAUSTED
    assert decide_next_step(_attempt(1, fallback=TG), failed, SCHEDULE, False).step is NextStep.EXHAUSTED


def test_chain_ends_quietly_when_other_channel_delivered() -> None:
    decision = decide_next_step(_attempt(1), DeliveryStatus.PERMANENT_FAILURE, SCHEDULE, True)
    assert decision.step is NextStep.GIVE_UP


def test_digest_only_after_threshold_and_for_allowed_types() -> None:
    policy = DigestPolicy(timedelta(minutes=10), threshold=3)
    assert not should_digest(policy, True, 2)
    assert should_digest(policy, True, 3)
    assert not should_digest(policy, False, 30)  # FR-3, FR-4 не склеиваются
    assert not should_digest(DigestPolicy(timedelta(minutes=10), 0), True, 30)


def test_template_substitutes_whitelisted_fields_only() -> None:
    rendered = render_template(MessageTemplate("{alert_title}", "Рейс {tms_trip_id}, {unit_id}"), {"alert_title": "T"})
    assert (rendered.subject, rendered.body) == ("T", "Рейс —, —")
    assert render_template(MessageTemplate(None, "x"), {}).subject == ""


@pytest.mark.parametrize("text", ["{employee_phone}", "{alert_title.__class__}", "{alert_title!r}", "{severity:>9}",
                                  "{0}", "{unclosed"])  # fmt: skip
def test_template_rejects_unknown_fields_and_format_tricks(text: str) -> None:
    with pytest.raises(TemplateRenderError):
        validate_template(text)


def test_every_alert_value_can_be_used_in_template() -> None:
    # Регрессия: {sensor} был в значениях, но не в белом списке, и письма FR-9 «Датчик молчит» не отправлялись.
    values = alert_message_values(MessageContext(_alert(sensor="temp-1"), "Датчик молчит", UTC))
    body = " ".join(f"{{{name}}}" for name in values)
    assert "temp-1" in render_template(MessageTemplate(None, body), values).body


def _alert(**changes: object) -> Alert:
    alert = Alert(uuid4(), "FR-1", "k", Severity.HIGH, AlertStatus.CREATED, datetime(2026, 1, 5, 21, 30, tzinfo=UTC), 1,
                  unit_id="U-7", compartment=2, criteria_snapshot=CriteriaSnapshot(tms_trip_id="T-9"))  # fmt: skip
    return replace(alert, **changes)  # type: ignore[arg-type]


def test_message_values_use_local_time_and_late_note() -> None:
    context = MessageContext(_alert(late=True), "Температура", ZoneInfo("Europe/Minsk"), "https://x/r/t")
    values = alert_message_values(context)
    assert values["triggered_at"] == "06.01.2026 00:30"  # UTC+3: дата сменилась
    assert values["severity"] == "высокая" and values["compartment"] == "2"
    assert values["late_note"] and values["reaction_url"] == "https://x/r/t"
    assert digest_line(context) == "06.01.2026 00:30 · Температура · T-9 · https://x/r/t"


def test_message_values_for_alert_without_trip() -> None:
    context = MessageContext(_alert(compartment=None, criteria_snapshot=CriteriaSnapshot()), "Связь", UTC)
    values = alert_message_values(context)
    assert (values["tms_trip_id"], values["compartment"], values["late_note"]) == ("", "", "")
    assert digest_line(context) == "05.01.2026 21:30 · Связь · U-7"


@pytest.mark.parametrize(
    ("address", "masked"),
    [("ivan.petrov@corp.by", "iv***@corp.by"), ("123456789", "***789"), ("12", "***")],
)
def test_address_is_masked_for_delivery_journal(address: str, masked: str) -> None:
    assert mask_address(address) == masked


def _employee(**changes: object) -> Employee:
    identities = (ExternalIdentity(IdentitySystem.TELEGRAM, "555"), ExternalIdentity(IdentitySystem.TRUCKOFFICE, "D1"))
    employee = Employee(uuid4(), "h", "Иван", "ivan@corp.by", None, None, True, identities)
    return replace(employee, **changes)  # type: ignore[arg-type]


def test_channel_address_comes_from_card_or_external_identity() -> None:
    employee = _employee()
    assert channel_address(employee, MAIL) == "ivan@corp.by"
    assert channel_address(employee, TG) == "555"
    assert channel_address(employee, TO) == "D1"
    assert channel_address(employee, Channel.VIBER) is None
    assert channel_address(_employee(email=""), MAIL) is None


def test_inactive_or_pseudonymized_employee_gets_nothing() -> None:
    assert channel_address(_employee(active=False), MAIL) is None
    assert channel_address(_employee(pseudonymized_at=datetime.now(UTC)), TG) is None


def _assignment(status: AssignmentStatus, required: bool = True) -> AlertAssignment:
    return AlertAssignment(uuid4(), uuid4(), uuid4(), 0, required, status, datetime.now(UTC) + timedelta(minutes=15))


def test_reaction_before_delivery_is_recorded_as_notified_first() -> None:
    assignments = [_assignment(AssignmentStatus.ACKNOWLEDGED), _assignment(AssignmentStatus.PENDING)]
    events = alert_events_after_reaction(AlertStatus.CREATED, AssignmentStatus.ACKNOWLEDGED,
                                         ClosingPolicy.ALL_REQUIRED, assignments)  # fmt: skip
    assert events == (AlertEvent.NOTIFIED, AlertEvent.ACKNOWLEDGED)


def test_policy_any_closes_with_first_resolution() -> None:
    assignments = [_assignment(AssignmentStatus.RESOLVED), _assignment(AssignmentStatus.PENDING)]
    events = alert_events_after_reaction(
        AlertStatus.NOTIFIED, AssignmentStatus.RESOLVED, ClosingPolicy.ANY, assignments
    )
    assert events == (AlertEvent.ACKNOWLEDGED, AlertEvent.RESOLVED_BY_POLICY)
    strict = alert_events_after_reaction(AlertStatus.ACKNOWLEDGED, AssignmentStatus.RESOLVED,
                                         ClosingPolicy.ALL_REQUIRED, assignments)  # fmt: skip
    assert strict == ()


def test_rejection_does_not_acknowledge_alert() -> None:
    assignments = [_assignment(AssignmentStatus.REJECTED)]
    assert alert_events_after_reaction(AlertStatus.NOTIFIED, AssignmentStatus.REJECTED, ClosingPolicy.ANY,
                                       assignments) == ()  # fmt: skip
