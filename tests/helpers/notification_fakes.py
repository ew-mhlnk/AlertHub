"""Подделки портов этапа 3: получатели, сотрудники, журнал доставки, ссылки, шаблоны, аудит — в памяти."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from alert_hub.application.ports.alerts import AlertConcurrencyError
from alert_hub.application.ports.audit import AuditRecord
from alert_hub.application.ports.employees import EmployeeCard, Employment, Responsible
from alert_hub.application.ports.notifications import (
    DeliveryRecord,
    NewReactionLink,
    NotificationParameters,
    StoredReactionLink,
)
from alert_hub.application.ports.tms import TmsOrder
from alert_hub.application.ports.tokens import IssuedToken
from alert_hub.domain.identity.employee import Employee, ExternalIdentity
from alert_hub.domain.models.alert import AlertAssignment
from alert_hub.domain.models.enums import Channel, IdentitySystem, RecipientRole
from alert_hub.domain.notifications.delivery import DeliveryStatus, RetrySchedule
from alert_hub.domain.notifications.digest import DigestPolicy
from alert_hub.domain.notifications.duty_schedule import DutySchedule
from alert_hub.domain.notifications.recipient_rule import RecipientRule
from alert_hub.domain.notifications.template import MessageTemplate, TemplatePurpose

ADMIN_ID = UUID("00000000-0000-4000-8000-0000000000ad")
"""Администратор по умолчанию: без матрицы в тесте каждый алерт назначается ему, как TECH-* в миграции 0012."""

NOTIFICATION_PARAMETERS = NotificationParameters(
    retry=RetrySchedule((timedelta(seconds=10), timedelta(seconds=60), timedelta(seconds=300))),
    link_ttl=timedelta(hours=24),
    zone=ZoneInfo("Europe/Minsk"),
    digest=DigestPolicy(window=timedelta(minutes=10), threshold=0),
)


class FixedNotificationParameters:
    """Параметры уведомлений; поле parameters можно заменить в тесте."""

    def __init__(self, parameters: NotificationParameters = NOTIFICATION_PARAMETERS) -> None:
        self.parameters = parameters

    async def load(self) -> NotificationParameters:
        return self.parameters


class FakeTokenHasher:
    """Предсказуемые токены token-1, token-2, …; хэш — с префиксом, чтобы не путать с токеном."""

    def __init__(self) -> None:
        self.issued: list[str] = []

    def issue(self) -> IssuedToken:
        token = f"token-{len(self.issued) + 1:02d}-{'x' * 20}"
        self.issued.append(token)
        return IssuedToken(token, self.hash(token))

    def hash(self, secret: str) -> str:
        return f"hash:{secret}"


@dataclass
class InMemoryNotifications:
    """Хранилище этапа 3 для всех транзакций теста."""

    rules: dict[str, list[RecipientRule]] = field(default_factory=dict)
    role_members: dict[RecipientRole, list[UUID]] = field(default_factory=lambda: {RecipientRole.ADMIN: [ADMIN_ID]})
    trip_members: dict[tuple[UUID, RecipientRole], list[UUID]] = field(default_factory=dict)
    employees: dict[UUID, Employee] = field(default_factory=dict)
    positions: dict[UUID, str | None] = field(default_factory=dict)
    orders: dict[str, TmsOrder] = field(default_factory=dict)
    assignments: list[AlertAssignment] = field(default_factory=list)
    deliveries: list[DeliveryRecord] = field(default_factory=list)
    links: dict[str, StoredReactionLink] = field(default_factory=dict)
    templates: dict[tuple[TemplatePurpose, Channel], MessageTemplate] = field(default_factory=dict)
    audit: list[AuditRecord] = field(default_factory=list)
    responsibles: dict[UUID, list[Responsible]] = field(default_factory=dict)
    duty_schedules: dict[UUID, DutySchedule] = field(default_factory=dict)

    def add_employee(self, name: str, *identities: tuple[IdentitySystem, str], email: str | None = None) -> UUID:
        """Активный сотрудник с внешними ID."""
        employee_id = uuid4()
        links = tuple(ExternalIdentity(system, external_id) for system, external_id in identities)
        self.employees[employee_id] = Employee(employee_id, f"tabn:{name}", name, email, None, None, True, links)
        return employee_id

    def assignments_of(self, alert_id: UUID) -> list[AlertAssignment]:
        return [item for item in self.assignments if item.alert_id == alert_id]


class FakeAssignments:
    """AssignmentRepository с проверкой version и «один активный на сотрудника», как в БД."""

    def __init__(self, store: InMemoryNotifications) -> None:
        self.store = store

    async def get_assignment(self, assignment_id: UUID) -> AlertAssignment | None:
        found = next((item for item in self.store.assignments if item.id == assignment_id), None)
        return None if found is None else replace(found)

    async def list_assignments(self, alert_id: UUID) -> Sequence[AlertAssignment]:
        return [replace(item) for item in self.store.assignments_of(alert_id)]

    async def add_assignment(self, assignment: AlertAssignment) -> None:
        self.store.assignments.append(replace(assignment))

    async def save_assignment(self, assignment: AlertAssignment) -> AlertAssignment:
        index = next(i for i, item in enumerate(self.store.assignments) if item.id == assignment.id)
        if self.store.assignments[index].version != assignment.version:
            raise AlertConcurrencyError(str(assignment.id))
        saved = replace(assignment, version=assignment.version + 1)
        self.store.assignments[index] = saved
        return replace(saved)


class FakeEmployees:
    """EmployeeRepository и TripResponsibleRepository в памяти."""

    def __init__(self, store: InMemoryNotifications) -> None:
        self.store = store

    async def find_by_external_id(self, system: IdentitySystem, external_id: str) -> Employee | None:
        wanted = ExternalIdentity(system, external_id)
        return next((item for item in self.store.employees.values() if wanted in item.identities), None)

    async def get(self, employee_id: UUID) -> Employee | None:
        return self.store.employees.get(employee_id)

    async def find_by_tabn(self, tabn_hash: str) -> Employee | None:
        return next((item for item in self.store.employees.values() if item.tabn_hash == tabn_hash), None)

    async def upsert_card(self, card: EmployeeCard) -> UUID:
        known = await self.find_by_tabn(card.tabn_hash)
        if known is not None:
            updated = replace(known, full_name=card.full_name, email=card.email, phone=card.phone)
            self.store.employees[known.id] = updated
            return known.id
        employee_id = uuid4()
        self.store.employees[employee_id] = Employee(
            employee_id, card.tabn_hash, card.full_name, card.email, card.phone, None, True, ()
        )
        return employee_id

    async def save_employment(self, employee_id: UUID, employment: Employment) -> None:
        known = self.store.employees[employee_id]
        self.store.employees[employee_id] = replace(known, active=employment.active, tms_version=employment.version)
        self.store.positions[employee_id] = employment.position_code

    async def external_ids(self, employee_id: UUID, system: IdentitySystem) -> Sequence[str]:
        employee = self.store.employees[employee_id]
        return [item.external_id for item in employee.identities if item.system is system]

    async def link_identity(self, employee_id: UUID, system: IdentitySystem, external_id: str) -> UUID:
        owner = await self.find_by_external_id(system, external_id)
        if owner is not None:
            return owner.id
        employee = self.store.employees[employee_id]
        identities = (*employee.identities, ExternalIdentity(system, external_id))
        self.store.employees[employee_id] = replace(employee, identities=identities)
        return employee_id

    async def replace(self, trip_id: UUID, responsibles: Sequence[Responsible]) -> None:
        self.store.responsibles[trip_id] = list(responsibles)
        for role in (RecipientRole.DRIVER, RecipientRole.MANAGER):
            members = [item.employee_id for item in responsibles if item.role == role]
            self.store.trip_members[(trip_id, role)] = members


class FakeDeliveries:
    """DeliveryJournal в памяти (только добавление)."""

    def __init__(self, store: InMemoryNotifications) -> None:
        self.store = store

    async def append(self, record: DeliveryRecord) -> None:
        self.store.deliveries.append(record)

    async def has_delivered(self, assignment_id: UUID, count_cabinet: bool = True) -> bool:
        return any(item.assignment_id == assignment_id and item.status is DeliveryStatus.DELIVERED
                   and (count_cabinet or item.channel is not Channel.CABINET)
                   for item in self.store.deliveries)  # fmt: skip

    async def delivered_to_employee_since(self, employee_id: UUID, since: datetime) -> int:
        mine = {item.id for item in self.store.assignments if item.employee_id == employee_id}
        return sum(1 for item in self.store.deliveries
                   if item.assignment_id in mine and item.status is DeliveryStatus.DELIVERED)  # fmt: skip

    async def awaiting_digest(self, employee_id: UUID, channel: Channel) -> Sequence[UUID]:
        mine = {item.id for item in self.store.assignments if item.employee_id == employee_id}
        waiting: list[UUID] = []
        for record in self.store.deliveries:
            if record.assignment_id not in mine or record.channel is not channel:
                continue
            if record.status is DeliveryStatus.DIGESTED and record.assignment_id not in waiting:
                waiting.append(record.assignment_id)
            elif record.status is not DeliveryStatus.DIGESTED and record.assignment_id in waiting:
                waiting.remove(record.assignment_id)
        return waiting


class FakeReactionLinks:
    """ReactionLinkStore в памяти."""

    def __init__(self, store: InMemoryNotifications) -> None:
        self.store = store

    async def add(self, link: NewReactionLink) -> None:
        self.store.links[link.token_hash] = StoredReactionLink(link.assignment_id, link.expires_at, None)

    async def find(self, token_hash: str) -> StoredReactionLink | None:
        return self.store.links.get(token_hash)

    async def consume(self, token_hash: str, now: datetime) -> UUID | None:
        link = self.store.links.get(token_hash)
        if link is None or link.used_at is not None or link.expires_at <= now:
            return None
        self.store.links[token_hash] = replace(link, used_at=now)
        return link.assignment_id


class FakeTemplates:
    """TemplateCatalog: общий шаблон канала, без шаблона — None."""

    def __init__(self, store: InMemoryNotifications) -> None:
        self.store = store

    async def find(
        self, alert_type_code: str | None, purpose: TemplatePurpose, channel: Channel
    ) -> MessageTemplate | None:
        return self.store.templates.get((purpose, channel))


class FakeAudit:
    """AuditLogWriter в памяти."""

    def __init__(self, store: InMemoryNotifications) -> None:
        self.store = store

    async def append(self, record: AuditRecord) -> None:
        self.store.audit.append(record)
