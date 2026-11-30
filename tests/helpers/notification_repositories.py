"""Репозитории этапа 3 у подделки единицы работы: каждый — вид на общее InMemoryNotifications."""

from typing import Protocol

from helpers.notification_fakes import (
    FakeAssignments,
    FakeAudit,
    FakeDeliveries,
    FakeEmployees,
    FakeReactionLinks,
    FakeTemplates,
    InMemoryNotifications,
)
from helpers.recipient_fakes import FakeRecipients


class HasNotifications(Protocol):
    """Хранилище теста, в котором есть данные этапа 3."""

    notifications: InMemoryNotifications


class NotificationRepositories:
    """Примесь для FakeUnitOfWork: репозитории берут данные из self.store.notifications."""

    store: HasNotifications

    @property
    def notifications_store(self) -> InMemoryNotifications:
        return self.store.notifications

    @property
    def assignments(self) -> FakeAssignments:
        return FakeAssignments(self.notifications_store)

    @property
    def recipients(self) -> FakeRecipients:
        return FakeRecipients(self.notifications_store)

    @property
    def employees(self) -> FakeEmployees:
        return FakeEmployees(self.notifications_store)

    @property
    def trip_responsibles(self) -> FakeEmployees:
        return FakeEmployees(self.notifications_store)

    @property
    def deliveries(self) -> FakeDeliveries:
        return FakeDeliveries(self.notifications_store)

    @property
    def reaction_links(self) -> FakeReactionLinks:
        return FakeReactionLinks(self.notifications_store)

    @property
    def templates(self) -> FakeTemplates:
        return FakeTemplates(self.notifications_store)

    @property
    def audit(self) -> FakeAudit:
        return FakeAudit(self.notifications_store)
