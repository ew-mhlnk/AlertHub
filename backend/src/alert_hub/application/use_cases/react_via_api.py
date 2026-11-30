"""Реакция через REST: POST /api/v1/alerts/{id}/reactions (FR-31, FR-33, FR-35; пример 7.3; AGENTS 4, п. 21).

Сотрудник приходит ссылкой на свой ID во внешней системе. Клиент может действовать только от имени
сотрудников своей системы (identity_system): клиент TruckOffice не пришлёт реакцию «за» Telegram.
"""

from dataclasses import dataclass
from uuid import UUID

from alert_hub.application.ports.api_clients import ApiClient
from alert_hub.application.ports.notifications import NotificationStore, NotificationUnitOfWorkFactory
from alert_hub.application.use_cases.record_reaction import ReactionCommand, ReactionOutcome, RecordReaction
from alert_hub.domain.alerts.errors import IdentitySystemMismatchError, NotRecipientError, ReassignTargetError
from alert_hub.domain.alerts.statuses import Reaction, ReactionSource
from alert_hub.domain.journal.timeline import Actor, ActorType
from alert_hub.domain.models.enums import IdentitySystem


@dataclass(frozen=True, slots=True)
class EmployeeRef:
    """Сотрудник по ID во внешней системе (7.3)."""

    system: IdentitySystem
    external_id: str


@dataclass(frozen=True, slots=True)
class ApiReaction:
    """Тело запроса реакции и клиент, который её прислал."""

    alert_id: UUID
    employee: EmployeeRef
    reaction: Reaction
    client: ApiClient
    comment: str | None = None
    reassign_to: EmployeeRef | None = None


class ReactViaApi:
    """Находит сотрудника, проверяет права клиента по данным и применяет реакцию одной транзакцией."""

    def __init__(self, unit_of_work: NotificationUnitOfWorkFactory, record: RecordReaction) -> None:
        self._unit_of_work = unit_of_work
        self._record = record

    async def execute(self, request: ApiReaction) -> ReactionOutcome:
        """Ошибки — доменные исключения RecordReaction и IdentitySystemMismatchError (403)."""
        _check_identity_system(request)
        async with self._unit_of_work() as store:
            employee_id = await _resolve(store, request.employee)
            if employee_id is None:
                raise NotRecipientError("Сотрудник не найден среди получателей")
            reassign_to = None
            if request.reassign_to is not None:
                reassign_to = await _resolve(store, request.reassign_to)
                if reassign_to is None:
                    raise ReassignTargetError("Новый получатель не найден")
            actor = Actor(ActorType.API_CLIENT, str(request.client.id))
            command = ReactionCommand(request.alert_id, employee_id, request.reaction, ReactionSource.API, actor,
                                      request.comment, reassign_to)  # fmt: skip
            outcome = await self._record.execute(store, command)
            await store.commit()
        return outcome


def _check_identity_system(request: ApiReaction) -> None:
    allowed = request.client.identity_system
    refs = [request.employee] if request.reassign_to is None else [request.employee, request.reassign_to]
    for ref in refs:
        if allowed is None or ref.system is not allowed:
            raise IdentitySystemMismatchError("Клиент не может действовать от имени сотрудников этой системы")


async def _resolve(store: NotificationStore, ref: EmployeeRef) -> UUID | None:
    employee = await store.employees.find_by_external_id(ref.system, ref.external_id)
    return None if employee is None else employee.id
