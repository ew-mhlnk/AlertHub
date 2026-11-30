"""Решение правила → алерт: создать, записать повтор, авто-закрыть (FR-13, FR-14, FR-17, FR-44; AGENTS 4, пп. 1, 6, 7).

Один открытый алерт на ключ дедупликации: повторное срабатывание пишется в журнал открытого алерта,
а не создаёт новый (FR-14). Повторный прогон по тем же показаниям ничего не дублирует.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from alert_hub.application.ports.rules_store import RulesStore
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.alert_type import AlertType
from alert_hub.domain.alerts.criteria_snapshot import snapshot_criteria
from alert_hub.domain.alerts.dedup import DedupValues, is_episode_covered, render_dedup_key
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.factory import NewAlert
from alert_hub.domain.alerts.late_policy import auto_closes_by_readings, closes_on_creation
from alert_hub.domain.alerts.lifecycle import can_apply
from alert_hub.domain.binding.trip_binding import TripBinding
from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.reading import Reading
from alert_hub.domain.rules.rule import Episode, RuleDecision


@dataclass(frozen=True, slots=True)
class RuleOutcome:
    """Решение правила по одному объекту и всё, что нужно, чтобы превратить его в алерт.

    batch_message_ids — сообщения, ради которых запущены правила: только их показания дописываются
    в доказательства открытого алерта, и только их срабатывание пишется в журнал как повтор.
    """

    alert_type: AlertType
    decision: RuleDecision
    unit_id: str
    binding: TripBinding | None
    batch_message_ids: frozenset[UUID]


class ApplyRuleDecision:
    """Превращает решение правила в изменения алерта, журнала и доказательств."""

    def __init__(self, opener: OpenAlert, journal: RecordAlertEvent) -> None:
        self._opener = opener
        self._journal = journal

    async def execute(self, store: RulesStore, outcome: RuleOutcome) -> None:
        """Применяет решение в текущей транзакции."""
        dedup_key = render_dedup_key(outcome.alert_type.dedup_template, _dedup_values(outcome))
        open_alert = await store.alerts.find_open_by_dedup_key(dedup_key)
        if open_alert is not None:
            await self._update_open(store, open_alert, outcome)
            return
        episode = outcome.decision.episode
        if episode is None:
            return
        latest = await store.alerts.find_latest_by_dedup_key(dedup_key)
        if is_episode_covered(latest, episode.confirmed_at):
            return
        await self._open(store, dedup_key, outcome, episode)

    async def _update_open(self, store: RulesStore, alert: Alert, outcome: RuleOutcome) -> None:
        await store.evidence.append(alert.id, _batch_readings(outcome))
        cleared_at = outcome.decision.cleared_at
        if cleared_at is not None and cleared_at > alert.triggered_at:
            await self._auto_close(store, alert, outcome.alert_type, cleared_at)
            return
        episode = outcome.decision.episode
        if episode is None or episode.confirmed_by not in outcome.batch_message_ids:
            return
        if episode.confirmed_at > alert.triggered_at:
            # Новое срабатывание того же типа по тому же рейсу — в журнал открытого алерта (FR-14).
            details = (("violation_started_at", episode.started_at.isoformat()),)
            change = AlertChange(alert, AlertEvent.VIOLATION_REPEATED, episode.confirmed_at, details)
            await self._journal.execute(store, change)

    async def _auto_close(self, store: RulesStore, alert: Alert, alert_type: AlertType, cleared_at: datetime) -> None:
        # Из acknowledged авто-закрытия нет (диаграмма 4.6): такой алерт закрывает политика закрытия.
        if not auto_closes_by_readings(alert_type, alert.late) or not can_apply(alert.status, AlertEvent.AUTO_RESOLVED):
            return
        details = (("reason", "back_to_normal"), ("cleared_at", cleared_at.isoformat()))
        await self._journal.execute(store, AlertChange(alert, AlertEvent.AUTO_RESOLVED, cleared_at, details))

    async def _open(self, store: RulesStore, dedup_key: str, outcome: RuleOutcome, episode: Episode) -> None:
        alert_type = outcome.alert_type
        # Нарушение уже закончилось к моменту, когда мы о нём узнали: данные опоздали (FR-13).
        late = episode.cleared_at is not None
        subject = outcome.decision.subject
        new_alert = NewAlert(
            alert_type=alert_type,
            dedup_key=dedup_key,
            triggered_at=episode.confirmed_at,
            directory_revision=await store.alert_types.revision(),
            late=late,
            trip_id=outcome.binding.trip.id if outcome.binding else None,
            unit_id=outcome.unit_id,
            compartment=subject.compartment,
            sensor=subject.sensor,
            criteria_snapshot=snapshot_criteria(outcome.binding, subject.compartment),
        )
        alert = await self._opener.execute(store, new_alert, _created_details(episode, alert_type, late))
        await store.evidence.append(alert.id, _episode_readings(outcome, episode))
        if episode.cleared_at is not None and closes_on_creation(alert_type, late):
            details = (("reason", "late_policy"), ("late_policy", alert_type.late_policy.value))
            await self._journal.execute(
                store, AlertChange(alert, AlertEvent.AUTO_RESOLVED, episode.cleared_at, details)
            )


def _dedup_values(outcome: RuleOutcome) -> DedupValues:
    subject = outcome.decision.subject
    return DedupValues(
        type_code=outcome.alert_type.code,
        trip_id=outcome.binding.trip.tms_trip_id if outcome.binding else None,
        unit_id=outcome.unit_id,
        compartment=subject.compartment,
        sensor=subject.sensor,
    )


def _created_details(episode: Episode, alert_type: AlertType, late: bool) -> tuple[tuple[str, str], ...]:
    details = [("violation_started_at", episode.started_at.isoformat()), ("late", str(late).lower())]
    if late:
        details.append(("late_policy", alert_type.late_policy.value))
    return tuple(details)


def _batch_readings(outcome: RuleOutcome) -> list[Reading]:
    observations = outcome.decision.observations
    return [item.reading for item in observations if item.reading.message_id in outcome.batch_message_ids]


def _episode_readings(outcome: RuleOutcome, episode: Episode) -> list[Reading]:
    # Показания с окна «до срабатывания» и до последнего известного: по ним разбирают претензии (п. 16).
    since = episode.started_at - timedelta(seconds=outcome.alert_type.evidence_before_sec)
    return [item.reading for item in outcome.decision.observations if item.reading.recorded_at >= since]
