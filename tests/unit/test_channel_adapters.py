"""Адаптеры каналов: тела запросов, кнопки реакций и перевод ответов во временный/постоянный сбой (FR-33, FR-50, FR-51).

HTTP-каналы проверяются через httpx.MockTransport, почта — через SMTP-сервер заглушки channels-mock.
"""

import json
from collections.abc import AsyncIterator, Callable
from uuid import uuid4

import httpx
import pytest

from alert_hub.adapters.channels.mail import MailChannel
from alert_hub.adapters.channels.reaction_buttons import button_data, buttons_for, parse_button
from alert_hub.adapters.channels.registry import build_channels
from alert_hub.adapters.channels.telegram import TelegramChannel
from alert_hub.adapters.channels.truckoffice import TruckOfficeChannel
from alert_hub.adapters.channels.viber import ViberChannel
from alert_hub.application.ports.notification_channel import Notification
from alert_hub.config_channels import BotSettings, ChannelSettings, MailSettings, TruckOfficeSettings
from alert_hub.domain.alerts.statuses import Reaction
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus
from channels_mock.inbox import INBOX, Failure
from channels_mock.smtp_server import start_smtp_server

REACTIONS = (Reaction.ACKNOWLEDGED, Reaction.REASSIGNED, Reaction.REJECTED, Reaction.HELP_REQUESTED)
BOT = BotSettings("https://bot.test", "secret-token")


def _notification(address: str = "42") -> Notification:
    return Notification(uuid4(), uuid4(), address, "Тема", "Текст", "https://x/r/t", REACTIONS)


Handler = Callable[[httpx.Request], httpx.Response]


def _client(handler: Handler, seen: list[httpx.Request]) -> httpx.AsyncClient:
    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return httpx.AsyncClient(transport=httpx.MockTransport(record))


def test_button_data_round_trip_and_garbage_is_ignored() -> None:
    assignment_id = uuid4()
    press = parse_button(button_data(Reaction.RESOLVED, assignment_id))
    assert press is not None and (press.reaction, press.assignment_id) == (Reaction.RESOLVED, assignment_id)
    for garbage in ("", "r:resolved", "x:resolved:" + str(assignment_id), "r:bogus:" + str(assignment_id),
                    "r:resolved:not-a-uuid", "r:reassigned:" + str(assignment_id)):  # fmt: skip
        assert parse_button(garbage) is None
    assert len(button_data(Reaction.HELP_REQUESTED, assignment_id).encode()) <= 64  # лимит Telegram


def test_reassign_has_no_messenger_button() -> None:
    labels = [label for label, _ in buttons_for(REACTIONS, uuid4())]
    assert labels == ["Принял", "Отклонить", "Нужна помощь"]


async def test_telegram_sends_inline_keyboard_to_chat() -> None:
    seen: list[httpx.Request] = []
    async with _client(lambda _: httpx.Response(200, json={"ok": True}), seen) as client:
        result = await TelegramChannel(BOT, client).send(_notification())
    assert result.status is DeliveryStatus.DELIVERED
    assert str(seen[0].url) == "https://bot.test/botsecret-token/sendMessage"
    body = json.loads(seen[0].content)
    assert body["chat_id"] == "42" and len(body["reply_markup"]["inline_keyboard"]) == 3


@pytest.mark.parametrize(
    ("status_code", "expected", "error"),
    [
        (429, DeliveryStatus.TEMPORARY_FAILURE, "http_429"),
        (502, DeliveryStatus.TEMPORARY_FAILURE, "http_502"),
        (403, DeliveryStatus.PERMANENT_FAILURE, "http_403"),
    ],
)
async def test_http_status_maps_to_retry_or_fallback(status_code: int, expected: DeliveryStatus, error: str) -> None:
    async with _client(lambda _: httpx.Response(status_code), []) as client:
        result = await TelegramChannel(BOT, client).send(_notification())
    assert (result.status, result.error) == (expected, error)


async def test_network_error_is_temporary() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    async with _client(fail, []) as client:
        for channel in (TelegramChannel(BOT, client), ViberChannel(BOT, client),
                        TruckOfficeChannel(TruckOfficeSettings("https://to.test", "k"), client)):  # fmt: skip
            result = await channel.send(_notification())
            assert (result.status, result.error) == (DeliveryStatus.TEMPORARY_FAILURE, "ConnectTimeout")


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (httpx.Response(200, json={"status": 0}), DeliveryStatus.DELIVERED),
        (httpx.Response(200, json={"status": 6}), DeliveryStatus.PERMANENT_FAILURE),
        (httpx.Response(200, json={"status": 12}), DeliveryStatus.TEMPORARY_FAILURE),
        (httpx.Response(200, text="not json"), DeliveryStatus.TEMPORARY_FAILURE),
        (httpx.Response(503), DeliveryStatus.TEMPORARY_FAILURE),
    ],
)
async def test_viber_status_in_body(reply: httpx.Response, expected: DeliveryStatus) -> None:
    seen: list[httpx.Request] = []
    async with _client(lambda _: reply, seen) as client:
        result = await ViberChannel(BOT, client).send(_notification())
    assert result.status is expected
    assert seen[0].headers["X-Viber-Auth-Token"] == "secret-token"
    assert len(json.loads(seen[0].content)["keyboard"]["Buttons"]) == 3


async def test_truckoffice_is_idempotent_per_assignment() -> None:
    seen: list[httpx.Request] = []
    notification = _notification("D-7")
    async with _client(lambda _: httpx.Response(202), seen) as client:
        result = await TruckOfficeChannel(TruckOfficeSettings("https://to.test", "k"), client).send(notification)
    assert result.status is DeliveryStatus.DELIVERED
    assert seen[0].headers["Idempotency-Key"] == f"alerthub-{notification.assignment_id}"
    body = json.loads(seen[0].content)
    assert body["driver_id"] == "D-7" and "reassigned" in body["reactions"]


@pytest.fixture
async def smtp_port() -> AsyncIterator[int]:
    INBOX.clear("mail")
    server = await start_smtp_server("127.0.0.1", 0)
    try:
        yield server.sockets[0].getsockname()[1]
    finally:
        server.close()
        await server.wait_closed()
        INBOX.clear("mail")


def _mail(port: int) -> MailChannel:
    return MailChannel(MailSettings("127.0.0.1", port, "alerthub@test"), timeout_sec=5)


async def test_mail_delivers_letter_with_link(smtp_port: int) -> None:
    notification = _notification("anna@example.test")
    result = await _mail(smtp_port).send(notification)
    assert result.status is DeliveryStatus.DELIVERED
    [letter] = INBOX.messages["mail"]
    assert letter["to"] == ["anna@example.test"] and letter["subject"] == "Тема"
    headers = letter["headers"]
    assert isinstance(headers, dict) and headers["Auto-Submitted"] == "auto-generated"
    assert headers["X-AlertHub-Alert-Id"] == str(notification.alert_id)


@pytest.mark.parametrize(("code", "expected"), [(550, DeliveryStatus.PERMANENT_FAILURE),
                                                 (451, DeliveryStatus.TEMPORARY_FAILURE)])  # fmt: skip
async def test_mail_refusal_maps_to_failure_kind(smtp_port: int, code: int, expected: DeliveryStatus) -> None:
    INBOX.failures["mail"] = Failure(code, 1)
    result = await _mail(smtp_port).send(_notification("anna@example.test"))
    assert (result.status, result.error) == (expected, f"smtp_{code}")


async def test_mail_server_down_is_temporary() -> None:
    result = await _mail(1).send(_notification("anna@example.test"))
    assert result.status is DeliveryStatus.TEMPORARY_FAILURE


async def test_only_configured_channels_are_built() -> None:
    async with httpx.AsyncClient() as client:
        none = build_channels(ChannelSettings(None, None, None, None), client)
        assert set(none) == {Channel.CABINET}  # кабинету внешняя система не нужна (D-17)
        settings = ChannelSettings(MailSettings("h", 25, "s"), BOT, BOT, TruckOfficeSettings("u", "k"))
        built = build_channels(settings, client)
    assert set(built) == set(Channel) - {Channel.WEBHOOK}  # webhooks — отдельный модуль (этап 5)
    assert {channel.needs_reaction_link for channel in built.values()} == {True, False}
