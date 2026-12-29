"""Адрес сотрудника в канале: email из карточки, ID мессенджеров и TruckOffice из ExternalIdentity (ТЗ 5.9)."""

from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.models.enums import Channel, IdentitySystem

_IDENTITY_FOR_CHANNEL: dict[Channel, IdentitySystem] = {
    Channel.TELEGRAM: IdentitySystem.TELEGRAM,
    Channel.VIBER: IdentitySystem.VIBER,
    Channel.TRUCKOFFICE: IdentitySystem.TRUCKOFFICE,
    # Кабинету адрес не нужен: достаточно, что сотрудник есть в TMS (D-17).
    Channel.CABINET: IdentitySystem.TMS,
}


def channel_address(employee: Employee, channel: Channel) -> str | None:
    """Куда отправлять или None, если адреса нет: тогда канал не подходит и сработает резервный (FR-51).

    Неактивный или псевдонимизированный сотрудник уведомлений не получает (AGENTS 4, п. 23); канал, отключённый
    сотруднику в консоли, считается без адреса.
    """
    if not employee.active or employee.pseudonymized_at is not None or channel in employee.muted_channels:
        return None
    if channel is Channel.MAIL:
        return employee.email or None
    system = _IDENTITY_FOR_CHANNEL.get(channel)
    for identity in employee.identities:
        if identity.system is system:
            return identity.external_id
    return None
