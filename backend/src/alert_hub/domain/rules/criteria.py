"""Как правила читают критерии задания рейса: рефзадание и диапазон с гистерезисом (ТЗ 4.1.1; AGENTS 4, п. 15)."""

from alert_hub.domain.models.trip import TripLeg
from alert_hub.domain.rules.rule import RuleContext, Verdict


def reefer_leg(context: RuleContext) -> TripLeg | None:
    """Активное задание, если это рефперевозка; иначе None — правила рефустановки не проверяются.

    В TMS незаполненный setpoint и режим неотличимы от 0 (4.1.1), поэтому без признака рефперевозки
    правила FR-1…FR-1c не запускаются, чтобы не создавать ложных алертов.
    """
    if context.binding is None or context.binding.leg is None:
        return None
    leg = context.binding.leg
    return leg if leg.is_reefer else None


def classify_range(value: float, low: int, high: int, hysteresis: float) -> Verdict:
    """Оценка значения относительно диапазона [low, high] из заказа.

    Сырое значение сравнивается с целыми границами без округления: 8,4 °C при high = 8 — нарушение
    (AGENTS 4, п. 15, D-4). Граница включительно: ровно high — ещё норма.
    Полоса гистерезиса — внутри диапазона у каждой границы; если диапазон уже двух полос, полоса
    сужается до половины диапазона, чтобы середина диапазона всегда считалась нормой.
    """
    if value < low or value > high:
        return Verdict.VIOLATION
    margin = min(hysteresis, (high - low) / 2)
    if value < low + margin or value > high - margin:
        return Verdict.MARGIN
    return Verdict.NORMAL
