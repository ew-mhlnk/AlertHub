"""Подделка RecipientDirectory (FR-30; AGENTS 4, п. 11): матрица, роли с графиком дежурств, руководитель."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from alert_hub.application.ports.recipients import RoleMember
from alert_hub.domain.models.enums import Channel, RecipientRole
from alert_hub.domain.notifications.recipient_rule import RecipientRule
from helpers.notification_fakes import InMemoryNotifications


class FakeRecipients:
    """RecipientDirectory: без матрицы типа — уровень 0, роль admin, канал mail."""

    def __init__(self, store: InMemoryNotifications) -> None:
        self.store = store

    async def rules_for(self, alert_type_code: str) -> Sequence[RecipientRule]:
        default = [RecipientRule(alert_type_code, 0, RecipientRole.ADMIN, 3600, True, (Channel.MAIL,))]
        return self.store.rules.get(alert_type_code, default)

    async def trip_members(self, trip_id: UUID, role: RecipientRole) -> Sequence[UUID]:
        return self.store.trip_members.get((trip_id, role), [])

    async def order_manager(self, tms_order_id: str) -> UUID | None:
        order = self.store.orders.get(tms_order_id)
        return None if order is None else order.manager_id

    async def role_members(self, role: RecipientRole, at: datetime) -> Sequence[RoleMember]:
        schedules = self.store.duty_schedules
        return [RoleMember(item, schedules.get(item)) for item in self.store.role_members.get(role, [])]

    async def supervisor_of(self, employee_id: UUID) -> UUID | None:
        employee = self.store.employees.get(employee_id)
        return None if employee is None else employee.supervisor_id
