"""GET /alerts/{id}/evidence: показания, на которых сработал алерт, норма и место (FR-1, FR-2; AGENTS 4, п. 16)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from alert_hub.application.ports.alert_queries import AlertQueries, EvidencePoint, SitePoint
from alert_hub.domain.alerts.errors import AlertNotFoundError
from alert_hub.domain.binding.geo import distance_m
from alert_hub.domain.models.enums import GeofenceKind
from alert_hub.domain.models.trip import GeoPoint
from alert_hub.domain.rules.evidence_norm import EvidenceNorm, evidence_norm
from alert_hub.domain.rules.rule import Rule


@dataclass(frozen=True, slots=True)
class NearestSite:
    """Ближайшая точка погрузки или выгрузки задания и расстояние до её центра."""

    kind: GeofenceKind
    distance_m: int


@dataclass(frozen=True, slots=True)
class AlertEvidenceView:
    """Доказательства алерта. position — где был трекер в момент срабатывания (None — координат нет)."""

    triggered_at: datetime
    norm: EvidenceNorm | None
    points: Sequence[EvidencePoint]
    points_total: int
    position: GeoPoint | None
    nearest_site: NearestSite | None


class ShowAlertEvidence:
    """Собирает числовые показания, норму по критериям алерта и место срабатывания."""

    def __init__(self, queries: AlertQueries, rules: Sequence[Rule]) -> None:
        self._queries = queries
        self._signals = {rule.code: rule.signals for rule in rules}

    async def execute(self, alert_id: UUID) -> AlertEvidenceView:
        """Ошибка: AlertNotFoundError (404)."""
        record = await self._queries.evidence(alert_id)
        if record is None:
            raise AlertNotFoundError(f"Алерт {alert_id} не найден")
        alert = record.alert
        signals = self._signals.get(alert.type_code, frozenset())
        return AlertEvidenceView(
            triggered_at=alert.triggered_at,
            norm=evidence_norm(signals, alert.criteria_snapshot, record.setpoint_tolerance),
            points=record.points,
            points_total=record.points_total,
            position=record.position,
            nearest_site=_nearest(record.position, record.sites),
        )


def _nearest(position: GeoPoint | None, sites: Sequence[SitePoint]) -> NearestSite | None:
    if position is None or not sites:
        return None
    distances = [(distance_m(position, site.center), site.kind) for site in sites]
    distance, kind = min(distances)
    return NearestSite(kind, round(distance))
