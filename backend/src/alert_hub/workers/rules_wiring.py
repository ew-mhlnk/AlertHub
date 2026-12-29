"""Сборка сценариев правил и алертов из портов (ТЗ 3.2: Binding, Rules, Alerts, Journal, Identity).

Новый алерт сразу получает получателей и задачи отправки в той же транзакции (этап 3, FR-30; AGENTS 3, п. 10).
"""

from dataclasses import dataclass

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.ingestion_unit_of_work import IngestionUnitOfWorkFactory
from alert_hub.application.ports.rules_store import RulesParametersSource
from alert_hub.application.ports.tokens import TokenHasher
from alert_hub.application.use_cases.apply_employee import ApplyEmployee
from alert_hub.application.use_cases.apply_order import ApplyOrder
from alert_hub.application.use_cases.apply_rule_decision import ApplyRuleDecision
from alert_hub.application.use_cases.apply_trip_snapshot import ApplyTripSnapshot, TripSnapshotAlerts
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.bind_waiting_trips import BindWaitingTrips, TripUnitAlerts
from alert_hub.application.use_cases.cancel_order import CancelOrder
from alert_hub.application.use_cases.cancel_trip import CancelTrip
from alert_hub.application.use_cases.evaluate_rules import EvaluateRules
from alert_hub.application.use_cases.identify_tms_employee import IdentifyTmsEmployee
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.order_hygiene_alerts import OrderHygieneAlerts
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.reevaluate_trip import ReevaluateTrip
from alert_hub.application.use_cases.reject_message import RejectMessage
from alert_hub.application.use_cases.report_invalid_clock import ReportInvalidClock
from alert_hub.application.use_cases.report_unrecoverable_gap import ReportUnrecoverableGap
from alert_hub.application.use_cases.run_rules_for_message import RunRulesForMessage
from alert_hub.application.use_cases.sync_trip_employees import SyncTripEmployees
from alert_hub.application.use_cases.track_leg_progress import TrackLegProgress
from alert_hub.domain.rules.catalog import default_rules


@dataclass(frozen=True, slots=True)
class RulesServices:
    """Готовые сценарии, которыми пользуются приём телеметрии, дозапрос и приём событий рейса."""

    run_rules: RunRulesForMessage
    reject: RejectMessage
    report_gap: ReportUnrecoverableGap
    apply_snapshot: ApplyTripSnapshot
    cancel_order: CancelOrder
    cancel_trip: CancelTrip
    apply_order: ApplyOrder
    apply_employee: ApplyEmployee
    waiting_trips: BindWaitingTrips
    invalid_clock: ReportInvalidClock


def build_rules_services(
    unit_of_work: IngestionUnitOfWorkFactory, parameters: RulesParametersSource, clock: Clock, tokens: TokenHasher
) -> RulesServices:
    """Связывает сценарии между собой. Правила — из каталога domain/rules/catalog.py.

    tokens — HMAC табельных номеров для карточек сотрудников из снимка рейса (5.9).
    """
    journal = RecordAlertEvent(clock)
    opener = OpenAlert(clock, AssignRecipients(clock), journal)
    evaluate_rules = EvaluateRules(default_rules(), ApplyRuleDecision(opener, journal), parameters)
    technical_alerts = RaiseTechnicalAlert(opener, journal, clock)
    reevaluate_trip = ReevaluateTrip(evaluate_rules)
    trip_unit_alerts = TripUnitAlerts(technical_alerts)
    hygiene = OrderHygieneAlerts(technical_alerts, parameters)
    identify = IdentifyTmsEmployee(tokens, technical_alerts)
    return RulesServices(
        run_rules=RunRulesForMessage(evaluate_rules, TrackLegProgress()),
        reject=RejectMessage(unit_of_work, technical_alerts),
        report_gap=ReportUnrecoverableGap(unit_of_work, technical_alerts),
        apply_snapshot=ApplyTripSnapshot(
            parameters,
            reevaluate_trip,
            TripSnapshotAlerts(trip_unit_alerts, hygiene, journal),
            SyncTripEmployees(identify),
        ),
        cancel_order=CancelOrder(journal),
        cancel_trip=CancelTrip(journal, hygiene),
        apply_order=ApplyOrder(identify, hygiene),
        apply_employee=ApplyEmployee(identify),
        waiting_trips=BindWaitingTrips(unit_of_work, reevaluate_trip, trip_unit_alerts),
        invalid_clock=ReportInvalidClock(technical_alerts),
    )
