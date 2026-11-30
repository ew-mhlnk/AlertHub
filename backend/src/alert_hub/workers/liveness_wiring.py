"""Сборка контроля молчания (этап 5): heartbeat PFT, периодическая проверка, снятие режима обслуживания.

FR-7, FR-8, FR-9, FR-10, FR-15, FR-16; AGENTS 4, пп. 12, 25. Новые алерты получают получателей и задачи отправки
так же, как алерты правил (OpenAlert, этап 3), и эскалируются по обычным таймерам SLA (этап 4).
"""

from dataclasses import dataclass

from alert_hub.application.ports.cache import LastSeenCache
from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.liveness import (
    HeartbeatParser,
    LivenessParametersSource,
    LivenessUnitOfWorkFactory,
    MaintenanceUnitOfWorkFactory,
)
from alert_hub.application.use_cases.apply_silence_plan import ApplySilencePlan, SilenceActions
from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.check_liveness import CheckLiveness, CheckLivenessDependencies
from alert_hub.application.use_cases.expire_unit_maintenance import ExpireUnitMaintenance
from alert_hub.application.use_cases.load_silence_snapshot import LoadSilenceSnapshot
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.open_silence_alert import OpenSilenceAlert
from alert_hub.application.use_cases.pft_link_alert import PftLinkAlert
from alert_hub.application.use_cases.raise_silence_level import RaiseSilenceLevel
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.record_pft_heartbeat import RecordPftHeartbeat, RecordPftHeartbeatDependencies
from alert_hub.application.use_cases.reject_message import RejectMessage
from alert_hub.application.use_cases.start_liveness_watch import StartLivenessWatch


@dataclass(frozen=True, slots=True)
class LivenessParts:
    """Порты контроля молчания."""

    unit_of_work: LivenessUnitOfWorkFactory
    maintenance_unit_of_work: MaintenanceUnitOfWorkFactory
    parameters: LivenessParametersSource
    heartbeat_parser: HeartbeatParser
    last_seen_cache: LastSeenCache
    clock: Clock
    reject: RejectMessage


@dataclass(frozen=True, slots=True)
class LivenessServices:
    """Готовые сценарии: consumer heartbeat, задачи liveness_check и maintenance_expiry, старт наблюдения."""

    heartbeat: RecordPftHeartbeat
    check: CheckLiveness
    start: StartLivenessWatch
    expire_maintenance: ExpireUnitMaintenance


def build_liveness_services(parts: LivenessParts) -> LivenessServices:
    """Связывает сценарии. Журнал и открытие алертов — те же, что у правил и технических алертов."""
    clock = parts.clock
    journal = RecordAlertEvent(clock)
    opener = OpenAlert(clock, AssignRecipients(clock), journal)
    link_alert = PftLinkAlert(RaiseTechnicalAlert(opener, journal, clock), journal)
    actions = SilenceActions(OpenSilenceAlert(opener, clock, parts.last_seen_cache), RaiseSilenceLevel(clock), journal)
    heartbeat = RecordPftHeartbeatDependencies(
        parts.unit_of_work, parts.heartbeat_parser, parts.parameters, clock, link_alert, parts.reject
    )
    check = CheckLivenessDependencies(
        unit_of_work=parts.unit_of_work,
        parameters=parts.parameters,
        clock=clock,
        link_alert=link_alert,
        snapshot=LoadSilenceSnapshot(parts.unit_of_work, parts.last_seen_cache),
        apply=ApplySilencePlan(parts.unit_of_work, actions, clock),
    )
    return LivenessServices(
        heartbeat=RecordPftHeartbeat(heartbeat),
        check=CheckLiveness(check),
        start=StartLivenessWatch(parts.unit_of_work, parts.parameters, clock),
        expire_maintenance=ExpireUnitMaintenance(parts.maintenance_unit_of_work, clock),
    )
