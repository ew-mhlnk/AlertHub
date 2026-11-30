"""Настройки каналов доставки из переменных окружения (FR-50; NFR-9: токены ботов — только в окружении).

Канал без настроек не подключается: попытка по нему сразу постоянная ошибка channel_not_configured,
и срабатывает резервный канал (FR-51). Так стенд без реальных ключей работает на заглушках.
"""

import os
from dataclasses import dataclass


def _optional(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


@dataclass(frozen=True, slots=True)
class MailSettings:
    """SMTP-сервер. username/password пусты — без авторизации (локальная заглушка)."""

    host: str
    port: int
    sender: str
    username: str | None = None
    password: str | None = None
    starttls: bool = False


@dataclass(frozen=True, slots=True)
class BotSettings:
    """Бот мессенджера: адрес API, токен и секрет входящих вызовов (заголовок Telegram, подпись Viber)."""

    api_base: str
    token: str
    webhook_secret: str | None = None


@dataclass(frozen=True, slots=True)
class TruckOfficeSettings:
    """REST TruckOffice: куда отправлять уведомления водителю и ключ доступа."""

    base_url: str
    api_key: str


@dataclass(frozen=True, slots=True)
class ChannelSettings:
    """Все каналы; None — канал не настроен. timeout_sec — таймаут каждого внешнего вызова (AGENTS 9.3)."""

    mail: MailSettings | None
    telegram: BotSettings | None
    viber: BotSettings | None
    truckoffice: TruckOfficeSettings | None
    timeout_sec: float = 10.0

    @classmethod
    def from_environment(cls) -> "ChannelSettings":
        """Читает ALERTHUB_SMTP_*, ALERTHUB_TELEGRAM_*, ALERTHUB_VIBER_*, ALERTHUB_TRUCKOFFICE_*."""
        return cls(
            mail=_mail(),
            telegram=_bot("TELEGRAM", "https://api.telegram.org"),
            viber=_bot("VIBER", "https://chatapi.viber.com/pa"),
            truckoffice=_truckoffice(),
            timeout_sec=float(os.environ.get("ALERTHUB_CHANNEL_TIMEOUT_SEC", "10")),
        )


def _mail() -> MailSettings | None:
    host = _optional("ALERTHUB_SMTP_HOST")
    if host is None:
        return None
    return MailSettings(
        host=host,
        port=int(os.environ.get("ALERTHUB_SMTP_PORT", "25")),
        sender=os.environ.get("ALERTHUB_SMTP_FROM", "alerthub@localhost"),
        username=_optional("ALERTHUB_SMTP_USERNAME"),
        password=_optional("ALERTHUB_SMTP_PASSWORD"),
        starttls=os.environ.get("ALERTHUB_SMTP_STARTTLS", "false").lower() == "true",
    )


def _bot(prefix: str, default_api: str) -> BotSettings | None:
    token = _optional(f"ALERTHUB_{prefix}_BOT_TOKEN")
    if token is None:
        return None
    api_base = os.environ.get(f"ALERTHUB_{prefix}_API_BASE", default_api).rstrip("/")
    return BotSettings(api_base, token, _optional(f"ALERTHUB_{prefix}_WEBHOOK_SECRET"))


def _truckoffice() -> TruckOfficeSettings | None:
    base_url = _optional("ALERTHUB_TRUCKOFFICE_BASE_URL")
    api_key = _optional("ALERTHUB_TRUCKOFFICE_API_KEY")
    if base_url is None or api_key is None:
        return None
    return TruckOfficeSettings(base_url.rstrip("/"), api_key)
