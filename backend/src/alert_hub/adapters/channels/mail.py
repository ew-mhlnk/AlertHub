"""Канал Mail: письмо через SMTP со ссылкой реакции в тексте (FR-34, FR-50; AGENTS 4, п. 17).

Отказ сервера 5xx (нет такого ящика) — постоянная ошибка, 4xx и сеть — временная (FR-51).
"""

from email.message import EmailMessage

import aiosmtplib

from alert_hub.application.ports.notification_channel import DeliveryResult, Notification
from alert_hub.config_channels import MailSettings
from alert_hub.domain.models.enums import Channel
from alert_hub.domain.notifications.delivery import DeliveryStatus

PERMANENT_SMTP_FROM = 500


class MailChannel:
    """Реализация NotificationChannel через aiosmtplib."""

    channel = Channel.MAIL
    needs_reaction_link = True

    def __init__(self, settings: MailSettings, timeout_sec: float) -> None:
        self._settings = settings
        self._timeout_sec = timeout_sec

    async def send(self, notification: Notification) -> DeliveryResult:
        """Письмо без вложений; автоответчики не должны отвечать на него (Auto-Submitted)."""
        settings = self._settings
        try:
            await aiosmtplib.send(
                _message(notification, settings.sender),
                hostname=settings.host,
                port=settings.port,
                username=settings.username,
                password=settings.password,
                start_tls=settings.starttls,
                timeout=self._timeout_sec,
            )
        except aiosmtplib.SMTPRecipientsRefused as error:
            # Адресат один; 4xx на RCPT (ящик переполнен, greylisting) — временно, 5xx — ящика нет.
            codes = [refused.code for refused in error.recipients] or [PERMANENT_SMTP_FROM]
            return _refused(min(codes))
        except aiosmtplib.SMTPResponseException as error:
            return _refused(error.code)
        except (aiosmtplib.SMTPException, OSError) as error:
            return DeliveryResult(DeliveryStatus.TEMPORARY_FAILURE, type(error).__name__)
        return DeliveryResult(DeliveryStatus.DELIVERED)


def _refused(code: int) -> DeliveryResult:
    kind = DeliveryStatus.PERMANENT_FAILURE if code >= PERMANENT_SMTP_FROM else DeliveryStatus.TEMPORARY_FAILURE
    return DeliveryResult(kind, f"smtp_{code}")


def _message(notification: Notification, sender: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = notification.address
    message["Subject"] = notification.subject or "Alert Hub"
    message["Auto-Submitted"] = "auto-generated"
    message["X-AlertHub-Alert-Id"] = str(notification.alert_id)
    message.set_content(notification.text)
    return message
