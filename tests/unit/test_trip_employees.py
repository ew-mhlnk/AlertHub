"""Дубль табельного номера в снимке рейса не портит карточку первого сотрудника (ТЗ 5.9; AGENTS 4, п. 1)."""

from dataclasses import replace

from alert_hub.application.use_cases.assign_recipients import AssignRecipients
from alert_hub.application.use_cases.identify_tms_employee import IdentifyTmsEmployee
from alert_hub.application.use_cases.open_alert import OpenAlert
from alert_hub.application.use_cases.raise_technical_alert import RaiseTechnicalAlert
from alert_hub.application.use_cases.record_alert_event import RecordAlertEvent
from alert_hub.application.use_cases.sync_trip_employees import SyncTripEmployees
from alert_hub.domain.identity.employee import Employee
from alert_hub.domain.identity.tms_employee import TmsEmployee
from alert_hub.domain.models.enums import RecipientRole
from helpers.ingestion_fakes import FixedClock, InMemoryIngestion
from helpers.notification_fakes import FakeTokenHasher
from helpers.rules_builders import trip

ANNA = TmsEmployee(RecipientRole.DRIVER, "tms-1", "T-77", "Анна", "anna@example.test", "+1")
BORIS = TmsEmployee(RecipientRole.MANAGER, "tms-2", "T-77", "Борис", "boris@example.test", "+2")
TRIP = trip()


async def _sync(store: InMemoryIngestion, *employees: TmsEmployee) -> list[RecipientRole]:
    """Обрабатывает снимок рейса и возвращает роли, попавшие в ответственные."""
    clock = FixedClock()
    journal = RecordAlertEvent(clock)
    technical = RaiseTechnicalAlert(OpenAlert(clock, AssignRecipients(clock), journal), journal, clock)
    async with store.unit_of_work() as unit:
        await SyncTripEmployees(IdentifyTmsEmployee(FakeTokenHasher(), technical)).execute(unit, TRIP, employees)
        await unit.commit()
    return [item.role for item in store.notifications.responsibles[TRIP.id]]


def _cards(store: InMemoryIngestion) -> list[Employee]:
    return [item for item in store.notifications.employees.values() if item.tabn_hash.startswith("hash:")]


def _ids(employee: Employee) -> list[str]:
    return [item.external_id for item in employee.identities]


async def test_duplicate_does_not_touch_first_card() -> None:
    store = InMemoryIngestion()
    assert await _sync(store, ANNA, BORIS) == [RecipientRole.DRIVER]
    # Следующие снимки: первый сотрудник по-прежнему получает алерты, второй — нет, в любом порядке.
    assert await _sync(store, BORIS, ANNA) == [RecipientRole.DRIVER]
    assert await _sync(store, BORIS) == []
    [card] = _cards(store)
    assert (card.full_name, card.email, card.phone, _ids(card)) == ("Анна", "anna@example.test", "+1", ["tms-1"])


async def test_first_employee_still_gets_card_updates() -> None:
    store = InMemoryIngestion()
    await _sync(store, ANNA, BORIS)
    await _sync(store, replace(ANNA, phone="+9"))
    assert [card.phone for card in _cards(store)] == ["+9"]


async def test_after_unlinking_wrong_id_the_right_one_takes_the_card() -> None:
    store = InMemoryIngestion()
    await _sync(store, ANNA, BORIS)
    [card] = _cards(store)
    store.notifications.employees[card.id] = replace(card, identities=())
    assert await _sync(store, BORIS, ANNA) == [RecipientRole.MANAGER]
    [card] = _cards(store)
    assert (card.full_name, _ids(card)) == ("Борис", ["tms-2"])


async def test_known_tms_id_with_other_tabn_creates_no_empty_card() -> None:
    store = InMemoryIngestion()
    await _sync(store, ANNA)
    assert await _sync(store, replace(ANNA, tabn="T-88")) == []
    assert [card.tabn_hash for card in _cards(store)] == ["hash:T-77"]
