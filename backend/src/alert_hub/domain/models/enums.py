"""Общие перечисления предметной области: критичность, режим установки, роли, каналы (ТЗ 4.1, 4.1.1, 5.9, FR-50)."""

from enum import StrEnum


class Severity(StrEnum):
    """Критичность алерта (таблица 4.1)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertCategory(StrEnum):
    """Группа типа алерта: по ней консоль делит алерты на вкладки (FR-11).

    cargo — груз, рефустановка и безопасность рейса; documents — документы рейса; link — связь с PFT и датчики;
    service — служебные алерты и качество данных (TECH-*).
    """

    CARGO = "cargo"
    DOCUMENTS = "documents"
    LINK = "link"
    SERVICE = "service"


class ReeferMode(StrEnum):
    """Режим рефустановки, один на все камеры (4.1.1). Коды TMS переводятся в него по справочнику."""

    CONTINUOUS = "continuous"
    AUTO = "auto"


class GeofenceKind(StrEnum):
    """Тип геозоны задания рейса (FR-2)."""

    LOADING = "loading"
    UNLOADING = "unloading"


class RecipientRole(StrEnum):
    """Роли получателей из матрицы FR-30 (ТЗ 10.1; AGENTS 4, п. 11)."""

    DRIVER = "driver"
    MANAGER = "manager"
    DISPATCHER = "dispatcher"
    SECURITY = "security"
    TECH = "tech"
    ADMIN = "admin"


class IdentitySystem(StrEnum):
    """Внешние системы, в которых у сотрудника есть свой ID (5.9)."""

    TMS = "tms"
    TRUCKOFFICE = "truckoffice"
    TELEGRAM = "telegram"
    VIBER = "viber"
    EMAIL = "email"


class Channel(StrEnum):
    """Каналы доставки уведомлений (FR-50)."""

    MAIL = "mail"
    VIBER = "viber"
    TELEGRAM = "telegram"
    TRUCKOFFICE = "truckoffice"
    WEBHOOK = "webhook"
