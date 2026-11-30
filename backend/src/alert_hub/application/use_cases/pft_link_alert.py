"""Алерт FR-7 «нет связи с PFT»: один на интеграцию (dedup FR-7:pft, AGENTS 4, п. 1).

Общий шаг для приёма heartbeat (закрытие при восстановлении) и для проверки по расписанию (открытие).
Оба сценария работают под блокировкой строки pft_link, поэтому не открывают и не закрывают FR-7 одновременно.
"""

from datetime import datetime

import structlog

from alert_hub.application.ports.liveness import LivenessStore
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert, TechnicalIssue
from alert_hub.application.use_cases.record_alert_event import AlertChange, RecordAlertEvent
from alert_hub.domain.alerts.dedup import DedupValues, render_dedup_key
from alert_hub.domain.alerts.events import AlertEvent
from alert_hub.domain.alerts.lifecycle import can_apply
from alert_hub.domain.liveness.link import PftLinkState
from alert_hub.domain.liveness.snapshot import FR_7
from alert_hub.domain.models.alert import Alert

logger = structlog.get_logger(__name__)

LINK_VALUES = DedupValues(type_code=FR_7)


class PftLinkAlert:
    """Находит, открывает и закрывает FR-7 в переданной транзакции."""

    def __init__(self, technical_alerts: RaiseTechnicalAlert, journal: RecordAlertEvent) -> None:
        self._technical_alerts = technical_alerts
        self._journal = journal

    async def find_open(self, store: LivenessStore) -> Alert | None:
        """Открытый FR-7 или None (тип выключен в справочнике — тоже None)."""
        alert_type = (await store.alert_types.load_active()).get(FR_7)
        if alert_type is None:
            return None
        return await store.alerts.find_open_by_dedup_key(render_dedup_key(alert_type.dedup_template, LINK_VALUES))

    async def raise_lost(self, store: LivenessStore, state: PftLinkState) -> None:
        """Открывает FR-7; повтор в журнал не пишется — проверка идёт каждую минуту."""
        last = "" if state.last_heartbeat_at is None else state.last_heartbeat_at.isoformat()
        issue = TechnicalIssue(LINK_VALUES, (("last_heartbeat_at", last),), record_repeat=False)
        await self._technical_alerts.execute(store, issue)
        logger.error("pft_link_lost", last_heartbeat_at=last)

    async def resolve(self, store: LivenessStore, now: datetime) -> None:
        """Закрывает открытый FR-7 (авто-закрытие «при восстановлении», ТЗ 4.1).

        Алерт, который уже взят в работу (acknowledged), по диаграмме 4.6 сам не закрывается — его закроет
        политика закрытия или человек.
        """
        alert = await self.find_open(store)
        if alert is None or not can_apply(alert.status, AlertEvent.AUTO_RESOLVED):
            return
        details = (("reason", "heartbeat_received"),)
        await self._journal.execute(store, AlertChange(alert, AlertEvent.AUTO_RESOLVED, now, details))
        logger.warning("pft_link_restored", alert_id=str(alert.id))
