"""Внешний «пульс» (AGENTS 4, п. 26): раз в интервал, только если сервис действительно готов.

Пульс уходит, только когда доступны PostgreSQL, RabbitMQ и Redis (та же проверка, что /health/ready).
Иначе пульс пропускается: процесс жив, но работать не может, и дежурные должны об этом узнать.
"""

import structlog

from alert_hub.application.ports.clock import Clock
from alert_hub.application.ports.heartbeat import HeartbeatLog, HeartbeatSender
from alert_hub.application.use_cases.check_readiness import CheckReadiness

logger = structlog.get_logger(__name__)


class SendHeartbeat:
    """Проверяет готовность и отправляет пульс."""

    def __init__(self, readiness: CheckReadiness, sender: HeartbeatSender, log: HeartbeatLog, clock: Clock) -> None:
        self._readiness = readiness
        self._sender = sender
        self._log = log
        self._clock = clock

    async def execute(self) -> bool:
        """True — пульс отправлен. Ошибки не пробрасываются: следующая попытка — через интервал."""
        report = await self._readiness.execute()
        if not report.ready:
            failed = [component.name for component in report.components if not component.healthy]
            logger.warning("heartbeat_skipped_not_ready", failed=failed)
            return False
        try:
            await self._sender.send()
        except Exception:
            logger.exception("heartbeat_send_failed")
            return False
        try:
            await self._log.mark_sent(self._clock.now())
        except Exception:  # Redis недоступен — метрика возраста пульса подрастёт, сам пульс уже ушёл
            logger.warning("heartbeat_mark_failed")
        return True
