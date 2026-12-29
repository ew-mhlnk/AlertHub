"""Значения для шаблона уведомления из алерта (FR-53). Местное время — только здесь, при рендеринге (NFR-6)."""

from dataclasses import dataclass
from datetime import tzinfo

from alert_hub.domain.models.alert import Alert
from alert_hub.domain.models.enums import Severity

SEVERITY_LABELS: dict[Severity, str] = {
    Severity.LOW: "низкая",
    Severity.MEDIUM: "средняя",
    Severity.HIGH: "высокая",
    Severity.CRITICAL: "критическая",
}
LATE_NOTE = "Данные пришли с опозданием: нарушение уже в прошлом, проверьте груз."
TIME_FORMAT = "%d.%m.%Y %H:%M"


@dataclass(frozen=True, slots=True)
class MessageContext:
    """Что нужно для текста: алерт, название типа из справочника, часовой пояс получателя и ссылка реакции."""

    alert: Alert
    alert_title: str
    zone: tzinfo
    reaction_url: str | None = None


def alert_message_values(context: MessageContext) -> dict[str, str]:
    """Поля шаблона. Координат и контактов здесь нет: текст уходит в Telegram и Viber (AGENTS 4, п. 23)."""
    alert = context.alert
    return {
        "alert_title": context.alert_title,
        "alert_type": alert.type_code,
        "severity": SEVERITY_LABELS[alert.severity],
        "tms_trip_id": alert.criteria_snapshot.tms_trip_id or "",
        "tms_order_id": alert.criteria_snapshot.tms_order_id or "",
        "unit_id": alert.unit_id or "",
        "compartment": "" if alert.compartment is None else str(alert.compartment),
        "sensor": alert.sensor or "",
        "triggered_at": local_time(context),
        "late_note": LATE_NOTE if alert.late else "",
        "reaction_url": context.reaction_url or "",
    }


def local_time(context: MessageContext) -> str:
    """Время срабатывания в часовом поясе получателя: хранится UTC, переводится только для текста (NFR-6)."""
    return context.alert.triggered_at.astimezone(context.zone).strftime(TIME_FORMAT)


def digest_line(context: MessageContext) -> str:
    """Одна строка сводки: тип, рейс, время и ссылка реакции (AGENTS 4, п. 26)."""
    alert = context.alert
    trip = alert.criteria_snapshot.tms_trip_id or alert.unit_id or "—"
    line = f"{local_time(context)} · {context.alert_title} · {trip}"
    if context.reaction_url:
        line = f"{line} · {context.reaction_url}"
    return line
