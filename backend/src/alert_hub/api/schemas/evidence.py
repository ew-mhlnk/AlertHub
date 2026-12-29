"""HTTP-схема AlertEvidence: показания для графика, норма и место срабатывания (contracts/openapi.yaml)."""

from pydantic import BaseModel

from alert_hub.api.schemas.utc_time import UtcDateTime
from alert_hub.application.use_cases.show_alert_evidence import AlertEvidenceView, NearestSite
from alert_hub.domain.models.trip import GeoPoint
from alert_hub.domain.rules.evidence_norm import EvidenceNorm


class EvidenceNormBody(BaseModel):
    """Норма: границы включительно и setpoint из заказа, °C."""

    metric: str
    low: int
    high: int
    setpoint: int | None


class EvidencePointBody(BaseModel):
    """Показание, °C."""

    recorded_at: UtcDateTime
    sensor: str
    value: float


class NearestSiteBody(BaseModel):
    """Ближайшая точка погрузки или выгрузки."""

    kind: str
    distance_m: int


class EvidencePositionBody(BaseModel):
    """Где был трекер в момент срабатывания."""

    lat: float
    lon: float
    nearest_site: NearestSiteBody | None


class AlertEvidenceBody(BaseModel):
    """Доказательства алерта."""

    triggered_at: UtcDateTime
    norm: EvidenceNormBody | None
    points: list[EvidencePointBody]
    points_total: int
    position: EvidencePositionBody | None


def alert_evidence(view: AlertEvidenceView) -> AlertEvidenceBody:
    """Ответ AlertEvidence."""
    points = [EvidencePointBody(recorded_at=p.recorded_at, sensor=p.sensor, value=p.value) for p in view.points]
    return AlertEvidenceBody(
        triggered_at=view.triggered_at,
        norm=_norm(view.norm),
        points=points,
        points_total=view.points_total,
        position=_position(view.position, view.nearest_site),
    )


def _norm(norm: EvidenceNorm | None) -> EvidenceNormBody | None:
    if norm is None:
        return None
    return EvidenceNormBody(metric=norm.metric.value, low=norm.low, high=norm.high, setpoint=norm.setpoint)


def _position(point: GeoPoint | None, site: NearestSite | None) -> EvidencePositionBody | None:
    if point is None:
        return None
    nearest = None if site is None else NearestSiteBody(kind=site.kind.value, distance_m=site.distance_m)
    return EvidencePositionBody(lat=point.lat, lon=point.lon, nearest_site=nearest)
