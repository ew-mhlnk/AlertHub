"""Единый формат ошибок API: code, message, details, trace_id (ТЗ 7.2; contracts/openapi.yaml Error).

Доменные исключения переводятся в HTTP-коды здесь, а не в сценариях: бизнес-логика не знает про HTTP.
"""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from alert_hub.adapters.observability.trace import current_trace_id
from alert_hub.api.idempotency import InvalidIdempotencyKeyError
from alert_hub.api.pagination import InvalidCursorError
from alert_hub.api.schemas.directories import IfMatchInvalidError, IfMatchMissingError
from alert_hub.application.ports import console_admin as console
from alert_hub.application.ports.admin import (
    ApiClientNotFoundError,
    DlqMessageNotFoundError,
    DlqMessageResolvedError,
    DlqReplayUnsupportedError,
)
from alert_hub.application.ports.alerts import AlertConcurrencyError
from alert_hub.application.ports.directories import (
    DirectoryInUseError,
    DirectoryRevisionConflictError,
    InvalidDirectoryError,
    UnknownDirectoryError,
)
from alert_hub.application.ports.documents import DocumentsUnavailableError
from alert_hub.application.ports.external_events import InvalidEventError
from alert_hub.application.ports.webhooks import UnsafeWebhookUrlError, WebhookSubscriptionNotFoundError
from alert_hub.application.use_cases.authenticate_api_client import ScopeMissingError, UnauthenticatedError
from alert_hub.application.use_cases.begin_idempotent_request import (
    IdempotencyKeyReusedError,
    IdempotentReplay,
    RequestInProgressError,
)
from alert_hub.application.use_cases.enforce_rate_limit import RateLimitedError
from alert_hub.application.use_cases.list_employee_alerts import EmployeeNotFoundError
from alert_hub.domain.alerts.errors import (
    AlertAlreadyClosedError,
    AlertNotFoundError,
    IdentitySystemMismatchError,
    InvalidReactionTransitionError,
    NotRecipientError,
    ReactionLinkGoneError,
    ReassignTargetError,
)
from alert_hub.domain.liveness.maintenance import InvalidMaintenanceError, UnknownUnitError

ERRORS: dict[type[Exception], tuple[int, str]] = {
    UnauthenticatedError: (401, "unauthorized"),
    ScopeMissingError: (403, "forbidden"),
    NotRecipientError: (403, "not_recipient"),
    IdentitySystemMismatchError: (403, "identity_system_mismatch"),
    AlertNotFoundError: (404, "not_found"),
    UnknownUnitError: (404, "not_found"),
    EmployeeNotFoundError: (404, "not_found"),
    ApiClientNotFoundError: (404, "not_found"),
    WebhookSubscriptionNotFoundError: (404, "not_found"),
    UnsafeWebhookUrlError: (422, "unsafe_webhook_url"),
    DlqMessageNotFoundError: (404, "not_found"),
    DlqMessageResolvedError: (409, "dlq_message_resolved"),
    DlqReplayUnsupportedError: (409, "dlq_replay_unsupported"),
    InvalidMaintenanceError: (400, "invalid_request"),
    InvalidIdempotencyKeyError: (400, "invalid_request"),
    InvalidCursorError: (400, "invalid_request"),
    IfMatchInvalidError: (400, "invalid_request"),
    UnknownDirectoryError: (404, "not_found"),
    DirectoryRevisionConflictError: (409, "revision_conflict"),
    DirectoryInUseError: (409, "directory_in_use"),
    IfMatchMissingError: (428, "precondition_required"),
    AlertAlreadyClosedError: (409, "alert_closed"),
    InvalidReactionTransitionError: (409, "invalid_reaction_transition"),
    AlertConcurrencyError: (409, "concurrent_update"),
    RequestInProgressError: (409, "request_in_progress"),
    ReactionLinkGoneError: (410, "link_gone"),
    DocumentsUnavailableError: (503, "documents_unavailable"),
    ReassignTargetError: (422, "reassign_target_invalid"),
    IdempotencyKeyReusedError: (422, "idempotency_key_reused"),
    InvalidEventError: (422, "invalid_event"),
    console.EmployeeNotFoundError: (404, "not_found"),
    console.IdentityTakenError: (409, "identity_taken"),
    console.LastAdminError: (409, "last_admin"),
    console.ChannelNotConfiguredError: (409, "channel_not_configured"),
    console.MessengerLinkUnavailableError: (409, "messenger_link_unavailable"),
}
"""Исключение → HTTP-код и машиночитаемый code."""


def error_response(status_code: int, code: str, message: str, details: object | None = None) -> JSONResponse:
    """Ответ в формате Error; trace_id — для поиска в логах (AGENTS 9.5)."""
    body: dict[str, object] = {"code": code, "message": message, "trace_id": current_trace_id()}
    if details is not None:
        body["details"] = details
    headers = {"WWW-Authenticate": "ApiKey, Bearer"} if status_code == 401 else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    """Подключает перевод доменных ошибок и ошибок проверки тела запроса."""
    for error_type, (status_code, code) in ERRORS.items():
        app.add_exception_handler(error_type, _handler(status_code, code))
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(RateLimitedError, _rate_limited)
    app.add_exception_handler(InvalidDirectoryError, _invalid_directory)
    app.add_exception_handler(IdempotentReplay, _replay)


def _handler(status_code: int, code: str) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    async def handle(_request: Request, error: Exception) -> JSONResponse:
        return error_response(status_code, code, str(error))

    return handle


async def _validation_error(_request: Request, error: Exception) -> JSONResponse:
    # Поля, не прошедшие проверку; само значение не возвращаем — в нём могут быть персональные данные.
    problems = error.errors() if isinstance(error, RequestValidationError) else []
    details = {"fields": [{"loc": list(item.get("loc", ())), "msg": item.get("msg", "")} for item in problems]}
    return error_response(400, "invalid_request", "Запрос не прошёл проверку", details)


async def _invalid_directory(_request: Request, error: Exception) -> JSONResponse:
    # Список проблем по записям: администратор видит, какую запись и какое поле поправить.
    problems = error.problems if isinstance(error, InvalidDirectoryError) else []
    return error_response(422, "invalid_directory", str(error), {"problems": problems})


async def _rate_limited(_request: Request, error: Exception) -> JSONResponse:
    # Retry-After подсказывает клиенту, когда откроется новое окно лимита (контракт TooManyRequests).
    retry_after = error.retry_after_sec if isinstance(error, RateLimitedError) else 1
    response = error_response(429, "rate_limited", str(error))
    response.headers["Retry-After"] = str(retry_after)
    return response


async def _replay(_request: Request, error: Exception) -> Response:
    # Повтор с тем же Idempotency-Key: первый ответ как есть, ничего не выполняется заново (NFR-2).
    if not isinstance(error, IdempotentReplay):
        return error_response(500, "internal_error", "Неожиданная ошибка")
    stored = error.response
    # В повторе может быть секрет (next_token, ключ клиента API): ни браузер, ни прокси его не кэшируют.
    headers = {"Idempotent-Replayed": "true", "Cache-Control": "no-store"}
    if stored.body is None:
        return Response(status_code=stored.status_code, headers=headers)
    return JSONResponse(status_code=stored.status_code, content=stored.body, headers=headers)
