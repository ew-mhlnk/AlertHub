"""FR-10 «неверное время на трекере»: показание с неправдоподобным recorded_at (AGENTS 4, п. 18; ТЗ 4.1).

Показание сохраняется, но правила по нему не запускаются; по трекеру открывается один FR-10 (dedup по трекеру).
Повторы в журнал не пишутся: трекер со сбитыми часами шлёт такие показания постоянно. Закрывается FR-10
проверкой молчания, когда от трекера пришло показание с верным временем (оно сдвигает LastSeen).
"""

from alert_hub.application.ports.rules_store import TechnicalAlertStore
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, TechnicalIssue
from alert_hub.domain.alerts.dedup import DedupValues
from alert_hub.domain.liveness.snapshot import FR_10
from alert_hub.domain.models.telemetry import TelemetryMessage


class ReportInvalidClock:
    """Открывает FR-10 в транзакции приёма сообщения (ack — только после коммита, NFR-1)."""

    def __init__(self, technical_alerts: RaiseTechnicalAlert) -> None:
        self._technical_alerts = technical_alerts

    async def execute(self, store: TechnicalAlertStore, message: TelemetryMessage) -> None:
        """Время устройства и время приёма — в журнал: по ним видно, спешат часы или отстают."""
        details = (
            ("message_id", str(message.message_id)),
            ("recorded_at", message.recorded_at.isoformat()),
            ("received_at", message.received_at.isoformat()),
        )
        issue = TechnicalIssue(DedupValues(FR_10, unit_id=message.unit_id), details, record_repeat=False)
        await self._technical_alerts.execute(store, issue)
