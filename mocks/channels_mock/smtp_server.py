"""Минимальный SMTP-сервер на asyncio: принимает письма Alert Hub и кладёт их в ящик mail (NFR-11).

Только то, что нужно клиенту aiosmtplib без шифрования: EHLO/HELO, MAIL, RCPT, DATA, RSET, NOOP, QUIT.
Сбой из INBOX.failures отвечает на RCPT кодом 550 (постоянный) или 451 (временный).
"""

import asyncio
from email import message_from_bytes, policy

from channels_mock.inbox import INBOX

PERMANENT_FROM = 500


class SmtpSession:
    """Одно соединение клиента."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader, self.writer = reader, writer
        self.recipients: list[str] = []

    async def run(self) -> None:
        await self._reply("220 channels-mock ESMTP")
        while line := await self.reader.readline():
            command = line.decode(errors="replace").strip()
            verb = command[:4].upper()
            if verb == "QUIT":
                await self._reply("221 bye")
                break
            await self._handle(verb, command)
        self.writer.close()

    async def _handle(self, verb: str, command: str) -> None:
        if verb == "EHLO":
            await self._reply("250-channels-mock\r\n250 8BITMIME")
        elif verb == "RCPT":
            await self._recipient(command)
        elif verb == "DATA":
            await self._data()
        elif verb == "RSET":
            self.recipients = []
            await self._reply("250 ok")
        else:  # HELO, MAIL, NOOP и прочее — просто «ок»
            await self._reply("250 ok")

    async def _recipient(self, command: str) -> None:
        failure = INBOX.planned_failure("mail")
        if failure is not None:
            await self._reply("550 no such user" if failure >= PERMANENT_FROM else "451 try later")
            return
        self.recipients.append(command.split(":", 1)[1].strip().strip("<>"))
        await self._reply("250 ok")

    async def _data(self) -> None:
        await self._reply("354 end with .")
        lines: list[bytes] = []
        while (line := await self.reader.readline()) not in (b".\r\n", b".\n", b""):
            lines.append(line[1:] if line.startswith(b"..") else line)
        message = message_from_bytes(b"".join(lines), policy=policy.default)
        body = message.get_body(("plain",))
        INBOX.accept("mail", {
            "to": self.recipients, "subject": str(message["Subject"]),
            "headers": {key: str(value) for key, value in message.items()},
            "text": "" if body is None else body.get_content(),
        })  # fmt: skip
        self.recipients = []
        await self._reply("250 queued")

    async def _reply(self, text: str) -> None:
        self.writer.write(f"{text}\r\n".encode())
        await self.writer.drain()


async def start_smtp_server(host: str, port: int) -> asyncio.Server:
    """Запускает сервер; port 0 — свободный порт (для тестов)."""
    return await asyncio.start_server(lambda r, w: SmtpSession(r, w).run(), host, port)
