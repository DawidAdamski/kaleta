# SPDX-License-Identifier: AGPL-3.0-or-later
"""Domain exception hierarchy for Kaleta services."""

from __future__ import annotations


class KaletaError(Exception):
    """Base for expected domain errors surfaced to users.

    ``message`` is the English fallback: it is what logs, ``event_capture``
    and the REST API read, and what a toast shows when no translation key is
    given. ``message_key`` plus ``params`` let a raise site localize its
    *toast* without disturbing any of that — the view resolves
    ``t(message_key, **params)`` when a key is present, and falls back to
    ``message`` otherwise (see ``views.error_handling._notify_with_event``).
    Localization is opt-in per raise site, so un-migrated raises are
    unaffected.

    ``field`` names the request field the error is about, so that a form can
    show it there instead of in a toast.
    """

    code: str = "kaleta_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        message_key: str | None = None,
        params: dict[str, object] | None = None,
        field: str | None = None,
    ) -> None:
        self.message = message
        self.message_key = message_key
        self.params = params
        self.field = field
        if code is not None:
            self.code = code
        super().__init__(message)


class NotFoundError(KaletaError):
    code = "not_found"


class ValidationError(KaletaError):
    code = "validation_error"


class ConflictError(KaletaError):
    code = "conflict"


class StaleWriteError(ConflictError):
    """The row changed since the editor loaded it (``hosted-household-sharing`` §4).

    ``changed_by`` names the member behind the newer change when one is
    recorded, so the page can say whose change would be overwritten.
    """

    code = "stale_write"

    def __init__(
        self,
        message: str,
        *,
        changed_by: str | None = None,
        message_key: str | None = None,
        params: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message, message_key=message_key, params=params)
        self.changed_by = changed_by


class ImportError_(KaletaError):  # noqa: N818
    """CSV / bank import parse failures (not Python's built-in ImportError)."""

    code = "import_error"


class ForecastUnavailableError(KaletaError):
    code = "forecast_unavailable"


class PayloadTooLargeError(KaletaError):
    """A request body, or what it parses into, is over a configured cap."""

    code = "payload_too_large"


class ExternalServiceError(KaletaError):
    """Remote dependency unreachable or returned an unusable response."""

    code = "external_service"


class UnauthorizedError(KaletaError):
    code = "unauthorized"


class ForbiddenError(KaletaError):
    """Signed in, but this request may not do what it asks.

    ``cross_origin`` and ``csrf_failed`` say which proof a cookie write lacks.
    """

    code = "forbidden"


class StepUpRequiredError(ForbiddenError):
    """The action needs a fresh second-factor proof (``POST /session/step-up``) first.

    403, not 401: the caller is known, only the proof is stale. Raised by
    ``kaleta.auth.step_up.StepUp.require``; the SPA's step-up dialog answers it by
    asking for a code and sending the request again.
    """

    code = "step_up_required"

    def __init__(self) -> None:
        super().__init__(
            "Confirm it is you with a code first.",
            message_key="errors.session.step_up_required",
        )


class EmailNotVerifiedError(UnauthorizedError):
    """The password was right, but the e-mail address has not been confirmed yet."""

    code = "email_not_verified"


class EncryptionError(KaletaError):
    """A value stored under column encryption could not be read or written."""

    code = "encryption_error"


class TenantLockedError(KaletaError):
    """The account's data key is not unlocked in this session (or for this token).

    Encrypted columns can be neither read nor written until the member gives
    their data passphrase on ``/unlock``. A bearer token cannot unlock; it
    rides on an unlock its member made in a browser session.
    """

    code = "tenant_locked"


class TooManyAttemptsError(KaletaError):
    """A prompt for a secret is locked after too many wrong tries (``auth.secret_guard``).

    ``retry_after`` is the seconds left; the API answers 429 with it.
    """

    code = "too_many_attempts"

    def __init__(self, retry_after: int) -> None:
        super().__init__(
            f"Too many wrong tries. Try again in {retry_after} seconds.",
            message_key="errors.session.too_many_attempts",
            params={"seconds": retry_after},
        )
        self.retry_after = retry_after


class AttemptCounterUnavailableError(KaletaError):
    """The store that counts wrong secrets cannot be reached, so no secret is checked."""

    code = "attempts_unavailable"


class MigrationError(KaletaError):
    """Schema cannot be brought to the installed alembic head safely."""

    code = "migration_error"


def kaleta_error_http_status(exc: KaletaError) -> int:
    """Map domain errors to HTTP status codes (shared by API handlers and event capture)."""
    if isinstance(exc, UnauthorizedError):
        return 401
    if isinstance(exc, ForbiddenError):
        return 403
    if isinstance(exc, TenantLockedError):
        return 423
    if isinstance(exc, NotFoundError):
        return 404
    if isinstance(exc, ValidationError):
        return 422
    if isinstance(exc, ConflictError):
        return 409
    if isinstance(exc, PayloadTooLargeError):
        return 413
    if isinstance(exc, TooManyAttemptsError):
        return 429
    if isinstance(
        exc,
        (
            ForecastUnavailableError,
            ExternalServiceError,
            MigrationError,
            AttemptCounterUnavailableError,
        ),
    ):
        return 503
    return 500
