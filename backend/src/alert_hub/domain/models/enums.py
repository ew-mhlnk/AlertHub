"""Общие перечисления предметной области: критичность, режим установки, роли, каналы (ТЗ 4.1, 4.1.1, 5.9, FR-50)."""

from enum import StrEnum
from typing import ClassVar


class Severity(StrEnum):
    """Критичность алерта (таблица 4.1)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertCategory(StrEnum):
    """Группа типа алерта: по ней консоль делит алерты на вкладки (FR-11).

    cargo — груз, рефустановка и безопасность рейса; documents — документы рейса; order — просьбы
    заполнить заказ в TMS; link — связь с PFT и датчики; service — служебные алерты и качество данных (TECH-*).
    """

    CARGO = "cargo"
    DOCUMENTS = "documents"
    ORDER = "order"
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


class RecipientRole(str):
    """Код роли получателя из справочника recipient_roles (FR-30; ТЗ 10.1; AGENTS 4, п. 11; D-16).

    Не перечисление: новую роль администратор добавляет в справочнике без правки кода. Ниже — роли, которые
    есть сразу; код опирается только на driver, manager и admin.
    """

    __slots__ = ()

    DRIVER: ClassVar["RecipientRole"]
    MANAGER: ClassVar["RecipientRole"]
    DISPATCHER: ClassVar["RecipientRole"]
    SECURITY: ClassVar["RecipientRole"]
    TECH: ClassVar["RecipientRole"]
    ADMIN: ClassVar["RecipientRole"]

    @property
    def value(self) -> str:
        """Код роли строкой — как у остальных перечислений предметной области."""
        return str(self)


RecipientRole.DRIVER = RecipientRole("driver")
RecipientRole.MANAGER = RecipientRole("manager")
RecipientRole.DISPATCHER = RecipientRole("dispatcher")
RecipientRole.SECURITY = RecipientRole("security")
RecipientRole.TECH = RecipientRole("tech")
RecipientRole.ADMIN = RecipientRole("admin")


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
    CABINET = "cabinet"
    """Личный кабинет: алерт показывает сама страница, отправлять ничего не нужно (D-17)."""
    WEBHOOK = "webhook"
