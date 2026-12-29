"""Тип алерта из справочника AlertType: всё поведение типа задаётся здесь, а не ветками в коде (FR-11; AGENTS 3, 11)."""

from dataclasses import dataclass

from alert_hub.domain.alerts.statuses import ClosingPolicy, LatePolicy
from alert_hub.domain.models.enums import Severity
from alert_hub.domain.notifications.duty_schedule import DutySchedule
from alert_hub.domain.rules.rule import RuleSettings


@dataclass(frozen=True, slots=True)
class AlertType:
    """Запись справочника alert_types.

    dedup_template — шаблон ключа дедупликации (AGENTS 4, п. 1); варианты через « || », берётся первый,
    для которого известны все значения (например, по рейсу, а вне рейса — по трекеру).
    evidence_before_sec — сколько показаний до срабатывания сохранить в доказательства (AGENTS 4, п. 16).
    title — название типа для текста уведомления (FR-53). digest_allowed — можно ли склеивать уведомления
    этого типа в сводку при шторме (AGENTS 4, п. 26); для FR-3 и FR-4 — нельзя никогда.
    urgent — личного кабинета мало, алерт должен прийти и другим каналом (D-17).
    working_hours — рабочие часы офиса, если тип их соблюдает: ночью и в выходные молчит и срок ответа стоит (D-20).
    notify_all_levels — все уровни матрицы получают алерт сразу, без ожидания SLA (FR-42: FR-3, FR-4).
    """

    code: str
    default_severity: Severity
    closing_policy: ClosingPolicy
    auto_resolvable: bool
    late_policy: LatePolicy
    dedup_template: str
    evidence_before_sec: int
    rule_settings: RuleSettings
    title: str = ""
    digest_allowed: bool = True
    notify_all_levels: bool = False
    urgent: bool = False
    working_hours: DutySchedule | None = None
