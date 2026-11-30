"""Тестовый read-only эндпоинт документов TmsBridge (contracts/tms-documents.schema.json; AGENTS 4, п. 9).

Тест задаёт, какие документы вернуть и отвечает ли источник вообще: так проверяются FR-5, FR-6 и TECH-DOCS.
"""

import asyncio
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import date

import uvicorn
from fastapi import FastAPI, HTTPException


@dataclass
class DocumentsBridge:
    """Ответы заглушки. available = False — эндпоинт отвечает 503, как упавший TmsBridge."""

    documents: list[dict[str, object]] = field(default_factory=list)
    available: bool = True
    requests: list[dict[str, str]] = field(default_factory=list)

    def set_documents(self, *documents: "Document") -> None:
        """Заменяет документы, которые вернёт эндпоинт."""
        self.documents = [item.as_json() for item in documents]


@dataclass(frozen=True)
class Document:
    """Документ в формате контракта: чей, номер, тип, последний день действия и TVADOK.DAYEND."""

    subject_kind: str
    subject_id: str
    document_type: str
    valid_until: date
    warn_days: int | None = None

    def as_json(self) -> dict[str, object]:
        """Элемент items ответа GET /documents."""
        return {
            "subject_kind": self.subject_kind,
            "subject_id": self.subject_id,
            "document_type": self.document_type,
            "valid_until": self.valid_until.isoformat(),
            "warn_days": self.warn_days,
        }


def bridge_app(bridge: DocumentsBridge) -> FastAPI:
    """FastAPI-приложение с GET /documents поверх состояния bridge."""
    app = FastAPI()

    @app.get("/documents")
    async def documents(
        driver: str | None = None, tractor: str | None = None, trailer: str | None = None
    ) -> dict[str, object]:
        query = {
            name: value for name, value in (("driver", driver), ("tractor", tractor), ("trailer", trailer)) if value
        }
        bridge.requests.append(query)
        if not bridge.available:
            raise HTTPException(status_code=503, detail="oracle unavailable")
        # Как настоящий TmsBridge: только документы тех, кого спросили.
        asked = set(query.values())
        return {"items": [item for item in bridge.documents if item["subject_id"] in asked]}

    return app


@asynccontextmanager
async def running_documents_bridge(bridge: DocumentsBridge) -> AsyncIterator[str]:
    """Запускает заглушку на свободном порту и возвращает её адрес."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(bridge_app(bridge), host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    for _attempt in range(200):
        if server.started:
            break
        await asyncio.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await task
