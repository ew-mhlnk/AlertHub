"""Текстовый формат Prometheus 0.0.4 для GET /metrics (NFR-8; AGENTS 4, п. 32).

Формат простой, поэтому пишется вручную, без библиотеки prometheus_client (AGENTS 8.1): метрики Alert Hub —
снимок из БД и брокера на момент запроса, счётчики в памяти процесса не нужны.
Описание каждой метрики (HELP и TYPE) — в METRIC_CATALOG; правила оповещения — infra/prometheus/alert-rules.yml.
"""

from collections.abc import Sequence

from alert_hub.application.ports.metrics import MetricSample

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

METRIC_CATALOG: dict[str, tuple[str, str]] = {
    "alerthub_metrics_source_up": ("gauge", "Источник метрик доступен (1) или нет (0): postgres, rabbitmq, redis"),
    "alerthub_queue_messages": ("gauge", "Сообщений в очереди RabbitMQ"),
    "alerthub_queue_consumers": ("gauge", "Потребителей очереди RabbitMQ"),
    "alerthub_dlq_messages": ("gauge", "Сообщений в dlq_messages по статусу разбора (new — ждут дежурного)"),
    "alerthub_scheduled_jobs_pending": ("gauge", "Задач scheduled_jobs в ожидании"),
    "alerthub_scheduled_jobs_failed": ("gauge", "Проваленных задач scheduled_jobs (исчерпаны попытки)"),
    "alerthub_scheduled_jobs_lag_seconds": ("gauge", "Насколько самая старая просроченная задача отстаёт от run_at"),
    "alerthub_gap_recoveries_last_day": (
        "gauge",
        "Дозапросов пропусков seq за сутки: origin=stream — пропуск в потоке, reconcile — расхождение сверки",
    ),
    "alerthub_alerts_created_total": ("counter", "Алертов создано по типу за всё время"),
    "alerthub_alerts_open": ("gauge", "Открытых алертов по типу (TECH-* — технические)"),
    "alerthub_deliveries_last_hour": ("gauge", "Попыток доставки за час по каналу и статусу"),
    "alerthub_reaction_time_seconds": ("gauge", "Время от назначения до реакции за сутки, квантиль"),
    "alerthub_processing_delay_seconds": (
        "gauge",
        "Задержка от получения до записи показания за 5 мин, квантиль",
    ),
    "alerthub_readings_stored_last_5m": ("gauge", "Показаний сохранено за 5 минут"),
    "alerthub_last_reading_age_seconds": ("gauge", "Сколько секунд назад сохранено последнее показание"),
    "alerthub_pft_heartbeat_age_seconds": ("gauge", "Сколько секунд назад пришёл последний heartbeat PFT"),
    "alerthub_heartbeat_last_sent_timestamp_seconds": ("gauge", "Когда внешний пульс последний раз ушёл (unix)"),
}


def render(samples: Sequence[MetricSample]) -> str:
    """Метрики, сгруппированные по имени, с HELP и TYPE перед первым значением."""
    lines: list[str] = []
    by_name: dict[str, list[MetricSample]] = {}
    for sample in samples:
        by_name.setdefault(sample.name, []).append(sample)
    for name, group in by_name.items():
        kind, description = METRIC_CATALOG.get(name, ("untyped", ""))
        lines += [f"# HELP {name} {_escape_help(description)}", f"# TYPE {name} {kind}"]
        lines += [f"{name}{_labels(sample.labels)} {_number(sample.value)}" for sample in group]
    return "\n".join(lines) + "\n"


def _labels(labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return ""
    return "{" + ",".join(f'{key}="{_escape_label(value)}"' for key, value in labels) + "}"


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _escape_help(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n")


def _number(value: float) -> str:
    return str(int(value)) if value.is_integer() else repr(value)
