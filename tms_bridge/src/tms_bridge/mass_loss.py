"""Защита от сбоя view или прав в Oracle: массовое исчезновение записей не считается работой людей."""

MASS_LOSS_MIN = 5
"""До стольких пропаж за один проход — обычная работа."""


def is_mass_loss(lost: int, known: int) -> bool:
    """True — разом пропало больше половины того, что было. Разбор — в runbook."""
    return lost > MASS_LOSS_MIN and lost * 2 > known
