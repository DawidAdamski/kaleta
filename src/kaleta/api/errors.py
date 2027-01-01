# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared API error envelope and exception handlers."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import StatementError

from kaleta.auth.privacy_preferences import PrivacyPreferenceStore
from kaleta.exceptions import (
    KaletaError,
    TooManyAttemptsError,
    kaleta_error_http_status,
)
from kaleta.observability import bind_session_id

log = logging.getLogger(__name__)


#: Pydantic's own refusals a member can cause in a form, by its error type.
_VALIDATION_KEYS = {
    "string_too_long": "errors.field.too_long",
    "decimal_parsing": "errors.field.number",
    "decimal_type": "errors.field.number",
    "finite_number": "errors.field.number",
    "missing": "errors.field.required",
    "date_type": "errors.field.date",
    "date_parsing": "errors.field.date",
    "date_from_datetime_parsing": "errors.field.date",
    "date_from_datetime_inexact": "errors.field.date",
    # Their params are the bound from Pydantic's context: ``ge`` or ``gt``.
    "greater_than_equal": "errors.field.at_least",
    "greater_than": "errors.field.above",
}


@dataclass(frozen=True)
class ErrorDetails:
    """What a page of ours needs to show an error well; other clients may ignore it.

    ``message`` stays English. ``message_key`` with ``params`` is the same text in
    the locale files, and ``field`` the request field it is about.
    """

    message_key: str | None = None
    params: Mapping[str, object] | None = None
    field: str | None = None

    @classmethod
    def of(cls, exc: KaletaError) -> ErrorDetails:
        return cls(exc.message_key, exc.params, exc.field)

    @classmethod
    def of_validation(cls, error: Mapping[str, Any]) -> ErrorDetails:
        """From one entry of a ``RequestValidationError``: ``type``, ``loc``, ``ctx``, ``input``."""
        context: Mapping[str, object] = error.get("ctx") or {}
        kind = str(error.get("type"))
        if kind == "too_long" and isinstance(error.get("input"), str):
            # How Pydantic names the length of a text of one of the types in schemas/fields.
            kind = "string_too_long"
        key = context.get("message_key") or _VALIDATION_KEYS.get(kind)
        if key is None:
            return cls(field=cls._field_at(error))
        params = {name: value for name, value in context.items() if name != "message_key"}
        return cls(str(key), params, cls._field_at(error))

    @staticmethod
    def _field_at(error: Mapping[str, Any]) -> str | None:
        """A field of the body; one in a list as its path, such as ``variable_lines.0.name``."""
        match tuple(error.get("loc") or ()):
            case ("body", str(field)):
                return field
            case ("body", str(field), *rest) if rest and all(
                isinstance(part, str | int) for part in rest
            ):
                return ".".join(str(part) for part in (field, *rest))
            case _:
                return None

    def as_body(self) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if self.message_key:
            body["message_key"] = self.message_key
            # Text: they only fill the placeholders, and may be dates or amounts.
            body["params"] = {name: str(value) for name, value in (self.params or {}).items()}
        if self.field:
            body["field"] = self.field
        return body


def error_envelope(
    *,
    code: str,
    message: str,
    event_id: str | None = None,
    details: ErrorDetails | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message}
    if event_id:
        body["event_id"] = event_id
    if details is not None:
        body.update(details.as_body())
    return {"error": body}


def _code_from_http_status(status: int) -> str:
    return {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
        422: "validation_error",
        503: "service_unavailable",
    }.get(status, "error")


def _message_from_http_detail(detail: Any) -> tuple[str, str]:
    if isinstance(detail, dict):
        code = str(detail.get("code") or detail.get("error") or "error")
        message = str(detail.get("message") or detail.get("detail") or "Request failed")
        return code, message
    if isinstance(detail, list):
        return "validation_error", "Request validation failed"
    return "error", str(detail)


def _status_for(exc: KaletaError) -> int:
    return kaleta_error_http_status(exc)


async def kaleta_error_handler(request: Request, exc: KaletaError) -> JSONResponse:
    status = _status_for(exc)
    event_id: str | None = None
    if status >= 500:
        # Handlers receive the exc as an argument and may run outside an active
        # `except` (LOG004 flags log.exception here) — pass exc_info=exc so the
        # traceback is logged either way.
        log.error("Unhandled domain error: %s", exc.message, exc_info=exc)
        from kaleta.services.event_capture import capture_exception_async

        event_id = await capture_exception_async(
            exc,
            route=str(request.url.path),
            request_id=request.headers.get("x-request-id"),
            user_events_enabled=PrivacyPreferenceStore.events_enabled_if_known(),
        )
    # A locked prompt says when it opens again, in the header clients know.
    headers = (
        {"Retry-After": str(exc.retry_after)} if isinstance(exc, TooManyAttemptsError) else None
    )
    return JSONResponse(
        status_code=status,
        content=error_envelope(
            code=exc.code,
            message=exc.message,
            event_id=event_id,
            details=ErrorDetails.of(exc),
        ),
        headers=headers,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Runs outside the route's task: the browser session it bound comes back
    # from the request (``api.deps._cookie_user_id``), for the log line and the event.
    session_ref = getattr(request.state, "session_ref", None)
    bind_session_id(session_ref)
    log.error("Unhandled exception on %s", request.url.path, exc_info=exc)
    from kaleta.services.event_capture import capture_exception_async

    event_id = await capture_exception_async(
        exc,
        route=str(request.url.path),
        request_id=request.headers.get("x-request-id"),
        session_id=session_ref,
        user_events_enabled=PrivacyPreferenceStore.events_enabled_if_known(),
    )
    return JSONResponse(
        status_code=500,
        content=error_envelope(
            code="internal_error",
            message="An unexpected error occurred.",
            event_id=event_id,
        ),
    )


async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    code, message = _message_from_http_detail(exc.detail)
    if exc.status_code == 401 and code == "error":
        code = "unauthorized"
    if code == "error" and exc.status_code in (400, 404, 409, 422, 503):
        code = _code_from_http_status(exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_envelope(code=code, message=message),
    )


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    return JSONResponse(
        status_code=422,
        content=error_envelope(
            code="validation_error",
            message=errors[0]["msg"] if errors else "Request validation failed",
            details=ErrorDetails.of_validation(errors[0]) if errors else None,
        ),
    )


async def statement_error_handler(request: Request, exc: StatementError) -> JSONResponse:
    """A domain error raised while binding a value reaches us wrapped by SQLAlchemy.

    ``EncryptedText`` refuses to write while the account is locked; SQLAlchemy
    wraps that ``TenantLockedError`` in a ``StatementError`` whose ``orig`` is
    the domain error. Unwrapped, it answers like any other (``423``); any
    other statement error is the unhandled kind.
    """
    if isinstance(exc.orig, KaletaError):
        return await kaleta_error_handler(request, exc.orig)
    return await unhandled_exception_handler(request, exc)


def register_error_handlers(app: FastAPI) -> None:
    """Install Kaleta error handlers on a FastAPI (or NiceGUI) app."""
    app.add_exception_handler(KaletaError, kaleta_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StatementError, statement_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(HTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)
