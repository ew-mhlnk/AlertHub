"""Завершение запроса с Idempotency-Key: сохранить первый ответ (ТЗ 7.2; NFR-2; AGENTS 4, п. 25)."""

from alert_hub.application.ports.idempotency import IdempotencyStore, StoredResponse

SERVER_ERROR_FROM = 500


class FinishIdempotentRequest:
    """Сохраняет ответ под ключом или освобождает ключ после сбоя сервера."""

    def __init__(self, store: IdempotencyStore) -> None:
        self._store = store

    async def execute(self, owner: str, key: str, response: StoredResponse | None) -> None:
        """response = None — запрос упал с необработанной ошибкой.

        Ответы 5xx не запоминаются: это сбой сервера (например, недоступен TmsBridge), и повтор с тем же
        ключом должен выполниться заново, а не вернуть ту же ошибку на 24 часа. 4xx запоминаются: повтор
        того же запроса даст тот же ответ, а запомненный ответ защищает от гонки двух повторов.
        """
        if response is None or response.status_code >= SERVER_ERROR_FROM:
            await self._store.release(owner, key)
            return
        await self._store.complete(owner, key, response)
