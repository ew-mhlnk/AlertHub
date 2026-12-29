"""Сценарии этапа 2 поверх подделок: собираются тем же build_rules_services, что и в воркере."""

from alert_hub.adapters.pft.contract import PftContract
from alert_hub.adapters.pft.telemetry_parser import JsonSchemaTelemetryParser
from alert_hub.adapters.tms.contract import TmsContract
from alert_hub.adapters.tms.event_parser import JsonSchemaTripEventParser
from alert_hub.application.use_cases.apply_rule_decision import ApplyRuleDecision
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.evaluate_rules import EvaluateRules
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.process_telemetry import ProcessTelemetry, ProcessTelemetryDependencies
from alert_hub.application.use_cases.process_trip_event import ProcessTripEvent, ProcessTripEventDependencies
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.reevaluate_trip import ReevaluateTrip
from alert_hub.domain.rules.catalog import default_rules
from alert_hub.workers.rules_wiring import RulesServices, build_rules_services
from helpers.contracts import CONTRACTS_DIR
from helpers.ingestion_fakes import FixedClock, FixedParameters, InMemoryIngestion
from helpers.notification_fakes import FakeTokenHasher
from helpers.pft_fakes import FakeLastSeenCache
from helpers.rules_fakes import FixedRulesParameters

TELEMETRY_PARSER = JsonSchemaTelemetryParser(PftContract(CONTRACTS_DIR))
TRIP_EVENT_PARSER = JsonSchemaTripEventParser(TmsContract(CONTRACTS_DIR))


def rules_services(store: InMemoryIngestion) -> RulesServices:
    """Сценарии правил и алертов над хранилищем в памяти."""
    return build_rules_services(store.unit_of_work, FixedRulesParameters(), FixedClock(), FakeTokenHasher())


def process_telemetry(store: InMemoryIngestion, cache: FakeLastSeenCache | None = None) -> ProcessTelemetry:
    """Приём сообщения PFT целиком: seq, показания, правила, LastSeen."""
    services = rules_services(store)
    return ProcessTelemetry(
        ProcessTelemetryDependencies(
            unit_of_work=store.unit_of_work,
            parser=TELEMETRY_PARSER,
            parameters=FixedParameters(),
            last_seen_cache=cache or FakeLastSeenCache(),
            clock=FixedClock(),
            rules=services.run_rules,
            reject=services.reject,
            invalid_clock=services.invalid_clock,
        )
    )


def process_trip_event(store: InMemoryIngestion) -> ProcessTripEvent:
    """Приём события TmsBridge целиком."""
    services = rules_services(store)
    return ProcessTripEvent(
        ProcessTripEventDependencies(
            unit_of_work=store.unit_of_work,
            parser=TRIP_EVENT_PARSER,
            apply_snapshot=services.apply_snapshot,
            cancel_order=services.cancel_order,
            cancel_trip=services.cancel_trip,
            apply_order=services.apply_order,
            apply_employee=services.apply_employee,
            reject=services.reject,
        )
    )


def reevaluate(store: InMemoryIngestion) -> ReevaluateTrip:
    """Повторный прогон правил рейса (AGENTS 4, п. 20) отдельно от событий TMS."""
    clock = FixedClock()
    journal = RecordAlertEvent(clock)
    decision = ApplyRuleDecision(OpenAlert(clock, AssignRecipients(clock), journal), journal)
    return ReevaluateTrip(EvaluateRules(default_rules(), decision, FixedRulesParameters()))
