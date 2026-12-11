# SPDX-License-Identifier: AGPL-3.0-or-later
import logging
import os
from pathlib import Path
from typing import Literal

from pydantic import ValidationError as PydanticValidationError
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from kaleta.exceptions import ValidationError

logger = logging.getLogger(__name__)

_INSECURE_KEY = "change-me-in-production"
_DEFAULT_DATA_DIR = Path.home() / ".kaleta"
#: Docker's and Podman's place for secret files: ``/run/secrets/kaleta_secret_key``
#: is read as ``KALETA_SECRET_KEY`` (an environment variable still wins), so a
#: ``compose exec … kaleta-admin`` sees the same settings as the app.
_SECRETS_DIR = Path("/run/secrets")
#: A PostgreSQL on this machine; anything else is set with ``KALETA_DB_URL``.
_DEFAULT_DB_URL = "postgresql+asyncpg://kaleta@localhost:5432/kaleta"
_POSTGRES_ONLY = (
    "KALETA_DB_URL must name a PostgreSQL database (postgresql:// or "
    "postgresql+asyncpg://): Kaleta runs on "
    "PostgreSQL 16+ only (ADR-38) and does not migrate SQLite databases — "
    "see docs/getting-started.md."
)


def normalize_db_url(url: str) -> str:
    """Rewrite a driverless PostgreSQL URL to its async (asyncpg) equivalent."""
    scheme, _, remainder = url.partition("://")
    if "+" in scheme or "://" not in url:
        return url
    if scheme in {"postgresql", "postgres"}:
        return f"postgresql+asyncpg://{remainder}"
    return url


class Settings(BaseSettings):
    # A refused value is never echoed: a database URL or a key may carry a secret.
    model_config = SettingsConfigDict(
        env_prefix="KALETA_",
        env_file=".env",
        secrets_dir=_SECRETS_DIR if _SECRETS_DIR.is_dir() else None,
        extra="ignore",
        hide_input_in_errors=True,
    )

    db_url: str = _DEFAULT_DB_URL
    host: str = "127.0.0.1"
    port: int = 8080
    #: ``web`` (the browser app, with the REST API) or ``api`` (headless).
    mode: Literal["web", "api"] = "web"
    secret_key: str = _INSECURE_KEY
    debug: bool = False
    #: Serve the OpenAPI schema and Swagger UI at ``/api-docs`` (and
    #: ``/api-docs/openapi.json``). ``None`` (the default) follows ``debug``: on
    #: in development, off in a production-shaped run, so the API surface map is
    #: not handed to every unauthenticated client (security assessment F-2). Set
    #: ``KALETA_API_DOCS=true`` to publish the docs anyway, or ``false`` to keep
    #: them off even in debug. The API routes and their auth are unaffected.
    api_docs: bool | None = None
    #: A bearer token from the environment, for headless use (≥16 characters):
    #: the instance administrator, in their family — like any token, it reads
    #: encrypted data only while that member has an unlocked session. A value
    #: shaped like a family token (``kt_<digits>_…``) is read as one and never
    #: matches: choose another.
    api_token: str | None = None
    #: Hard server-side cap on a single uploaded file, in bytes (default 50 MiB).
    #: The import wizard's browser-side ``max_file_size`` reads the same value, so
    #: the two cannot drift; the handler rejects anything larger before reading it
    #: (security assessment F-4), independent of the browser limit.
    max_upload_bytes: int = 50 * 1024 * 1024
    #: Most rows one ``POST /api/v1/imports`` may carry (default 5 000). It
    #: bounds the per-row payee and duplicate queries of a single request.
    api_import_max_rows: int = 5000
    #: Most rows ``POST /api/v1/transactions/bulk`` and most ids
    #: ``POST /api/v1/transactions/bulk/category`` may carry (default 1 000).
    api_bulk_max_items: int = 1000
    session_ttl_hours: int = 72
    #: Hours without a request after which a UI session ends, however young it
    #: is (``0`` disables). Never longer than ``session_ttl_hours``.
    session_idle_hours: int = 12
    #: Mark the session cookie ``Secure``. The browser then never sends it over
    #: plain http, so on an http-only install login silently stops working —
    #: turn it on only behind TLS (a hosted deployment or a TLS reverse proxy).
    session_cookie_secure: bool = False
    #: ``strict`` drops the cookie on every navigation that starts outside the
    #: app, e-mail confirmation links included; ``lax`` is the safe default.
    session_cookie_samesite: Literal["lax", "strict"] = "lax"
    #: Stamp security response headers (CSP, ``X-Frame-Options``,
    #: ``X-Content-Type-Options``, ``Referrer-Policy``, ``Permissions-Policy``,
    #: and HSTS behind TLS) on every web response (security assessment F-8). On
    #: by default; an escape hatch for an unusual deploy.
    #: ``Strict-Transport-Security`` is sent only when ``session_cookie_secure``.
    security_headers_enabled: bool = True
    demo: bool = False
    events_enabled: bool = True
    event_retention_days: int = 7
    #: Fetch NBP Table A into ``public.nbp_rates`` at start-up and once a day
    #: (KAL-FXR-003). Off by default: a self-hosted instance stays offline
    #: unless its operator says otherwise.
    nbp_fetch: bool = False
    log_format: str = "text"  # text | json
    log_level: str = "INFO"
    bug_reports_enabled: bool = True
    bug_report_retention_days: int = 90
    bug_report_webhook: str | None = None
    bug_report_webhook_include_logs: bool = False
    bug_report_email: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True
    #: Let members deliver reminders through their own SMTP server or a
    #: messenger webhook. Off by default: on a hosted instance that means the
    #: server connecting to hosts its users choose. Even when on, a host that
    #: resolves to a private, loopback or link-local address is refused.
    notify_custom_channels: bool = False
    error_tracker_dsn: str | None = None
    #: Redis for state shared between replicas: NiceGUI session storage and
    #: the login rate limiter. Unset means files under ``~/.kaleta/nicegui``
    #: and counters in the process — one replica. Needs the ``hosted`` extra.
    redis_url: str | None = None
    #: Who checks passwords: ``local`` (argon2 hashes in the registry's
    #: ``local_identities``, ADR-38) or ``supabase`` (Supabase Auth over
    #: HTTPS). Every instance is the registry layout of ADR-35: a ``public``
    #: registry and one schema per family.
    auth_backend: Literal["local", "supabase"] = "local"
    supabase_url: str | None = None
    #: The instance administrators of a ``supabase`` instance, by e-mail
    #: (comma-separated). ``local`` logins carry the flag themselves
    #: (``local_identities.is_instance_admin``) and ignore this.
    instance_admins: str = ""
    supabase_anon_key: str | None = None
    #: Server-side only — admin calls such as deleting an auth user. Never sent
    #: to a browser, never logged.
    supabase_service_role_key: str | None = None
    #: Where this instance is reachable, for links in e-mails (verification,
    #: password reset). No trailing slash needed.
    public_url: str | None = None
    #: Field-level encryption of user-written text (``hosted-field-encryption``).
    #: ``passphrase`` (the only production setting): every such column is
    #: AES-256-GCM under a data key only an unlocked session holds. ``off``,
    #: accepted only with ``KALETA_DEBUG=true``: the same columns hold UTF-8
    #: under a plaintext format byte.
    encryption: Literal["off", "passphrase"] = "passphrase"
    #: Members one family may have, the owner and pending invitations included
    #: (``hosted-household-sharing``, ADR-38).
    household_max_members: int = 10

    @field_validator("db_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        normalized = normalize_db_url(value)
        # asyncpg is the one async driver installed; psycopg2 serves Alembic only.
        if not normalized.startswith("postgresql+asyncpg://"):
            raise ValueError(_POSTGRES_ONLY)
        if normalized != value:
            logger.info(
                "KALETA_DB_URL rewritten from %r to %r for async SQLAlchemy",
                value,
                normalized,
            )
        return normalized

    @field_validator("household_max_members")
    @classmethod
    def _validate_household_max_members(cls, value: int) -> int:
        if value < 1:
            raise ValueError("KALETA_HOUSEHOLD_MAX_MEMBERS must be >= 1")
        return value

    @field_validator("session_ttl_hours")
    @classmethod
    def _validate_session_ttl(cls, value: int) -> int:
        if value < 0:
            raise ValueError("KALETA_SESSION_TTL_HOURS must be >= 0 (0 disables expiry)")
        return value

    @field_validator("session_idle_hours")
    @classmethod
    def _validate_session_idle(cls, value: int) -> int:
        if value < 0:
            raise ValueError("KALETA_SESSION_IDLE_HOURS must be >= 0 (0 disables idle expiry)")
        return value

    @model_validator(mode="after")
    def _cap_session_idle(self) -> "Settings":
        # An idle window longer than the absolute TTL can never fire; the
        # config only says the same limit twice, so cap it rather than refuse
        # to start.
        ttl = self.session_ttl_hours
        if ttl > 0 and self.session_idle_hours > ttl:
            logger.warning(
                "KALETA_SESSION_IDLE_HOURS=%d exceeds KALETA_SESSION_TTL_HOURS=%d; capping to %d",
                self.session_idle_hours,
                ttl,
                ttl,
            )
            self.session_idle_hours = ttl
        return self

    @property
    def instance_admin_emails(self) -> frozenset[str]:
        """``KALETA_INSTANCE_ADMINS``, lower-cased."""
        return frozenset(
            part.strip().lower() for part in self.instance_admins.split(",") if part.strip()
        )

    @property
    def encryption_enabled(self) -> bool:
        """Whether encrypted columns encrypt (rather than store plaintext)."""
        return self.encryption == "passphrase"

    @property
    def api_docs_enabled(self) -> bool:
        """Whether to publish ``/api-docs`` — the override when set, else ``debug`` (F-2)."""
        return self.debug if self.api_docs is None else self.api_docs

    @field_validator("auth_backend", "encryption", mode="before")
    @classmethod
    def _normalize_mode_names(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("mode", mode="before")
    @classmethod
    def _refuse_the_desktop_window(cls, value: object) -> object:
        normalized = value.strip().lower() if isinstance(value, str) else value
        if normalized == "app":
            raise ValueError(
                "KALETA_MODE=app (the desktop window) is gone (ADR-38): run web and "
                "open Kaleta in a browser, or install it as an app from there."
            )
        return normalized

    @field_validator("auth_backend", mode="before")
    @classmethod
    def _refuse_the_fake_backend(cls, value: object) -> object:
        # Said out loud rather than as a bare "not one of": compose files
        # from before ADR-38 set it.
        if isinstance(value, str) and value.strip().lower() == "fake":
            raise ValueError(
                "KALETA_AUTH_BACKEND=fake is gone (ADR-38): use local, which needs "
                "no e-mail provider either."
            )
        return value

    @model_validator(mode="after")
    def _validate_auth_and_encryption(self) -> "Settings":
        if "KALETA_TENANCY" in os.environ:
            # Read by releases before ADR-38; a `single` install's database is
            # not migrated (the ADR), so say why the variable changes nothing.
            logger.warning(
                "KALETA_TENANCY is no longer read: every instance keeps a registry "
                "and one schema per family (ADR-38)."
            )
        if self.encryption == "off" and not self.debug:
            # The promise is that the operator cannot read a family's data;
            # turning that off is for a developer's laptop, not a deployment.
            raise ValueError(
                "Kaleta encrypts every family's data: KALETA_ENCRYPTION=off is "
                "accepted only with KALETA_DEBUG=true."
            )
        if self.auth_backend == "supabase":
            missing = [
                name
                for name, value in (
                    ("KALETA_SUPABASE_URL", self.supabase_url),
                    ("KALETA_SUPABASE_ANON_KEY", self.supabase_anon_key),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    "KALETA_AUTH_BACKEND=supabase needs " + " and ".join(missing) + " to be set."
                )
        return self

    @field_validator("session_cookie_samesite", mode="before")
    @classmethod
    def _normalize_samesite(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("event_retention_days")
    @classmethod
    def _validate_event_retention(cls, value: int) -> int:
        if value < 1:
            raise ValueError("KALETA_EVENT_RETENTION_DAYS must be >= 1")
        return value

    @field_validator("log_format")
    @classmethod
    def _validate_log_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"text", "json"}:
            raise ValueError("KALETA_LOG_FORMAT must be 'text' or 'json'")
        return normalized

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in logging.getLevelNamesMapping():
            raise ValueError("KALETA_LOG_LEVEL must be a Python logging level name")
        return normalized

    @field_validator("bug_report_retention_days")
    @classmethod
    def _validate_bug_report_retention(cls, value: int) -> int:
        if value < 1:
            raise ValueError("KALETA_BUG_REPORT_RETENTION_DAYS must be >= 1")
        return value

    @field_validator("max_upload_bytes")
    @classmethod
    def _validate_max_upload_bytes(cls, value: int) -> int:
        if value < 1:
            raise ValueError("KALETA_MAX_UPLOAD_BYTES must be >= 1")
        return value

    @field_validator("api_import_max_rows")
    @classmethod
    def _validate_api_import_max_rows(cls, value: int) -> int:
        if value < 1:
            raise ValueError("KALETA_API_IMPORT_MAX_ROWS must be >= 1")
        return value

    @field_validator("api_bulk_max_items")
    @classmethod
    def _validate_api_bulk_max_items(cls, value: int) -> int:
        if value < 1:
            raise ValueError("KALETA_API_BULK_MAX_ITEMS must be >= 1")
        return value

    @model_validator(mode="after")
    def _validate_secret_and_data_dir(self) -> "Settings":
        if not self.debug and self.secret_key == _INSECURE_KEY:
            raise ValueError(
                "KALETA_SECRET_KEY must be set to a secure value in production. "
                "Set KALETA_DEBUG=true to bypass this check in development."
            )
        _DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        return self


def _format_settings_error(exc: PydanticValidationError) -> str:
    """Summarise a settings ``ValidationError`` without echoing any value.

    pydantic records each offending field's raw ``input`` on the error (and
    ``hide_input_in_errors`` only masks ``str(exc)``, not ``exc.errors()``).
    For settings those inputs come from the environment / ``.env``, so the raw
    error can carry the start of ``KALETA_SECRET_KEY`` or another secret. We
    build the message from ``loc``, ``msg``, and ``type`` only — never
    ``input`` or ``ctx`` — so no secret reaches stderr or the logs.
    """
    parts: list[str] = []
    for err in exc.errors(include_url=False):
        loc = ".".join(str(segment) for segment in err["loc"]) or "(settings)"
        parts.append(f"{loc}: {err['msg']} [{err['type']}]")
    count = len(parts)
    noun = "error" if count == 1 else "errors"
    return f"Invalid Kaleta settings ({count} {noun}): {'; '.join(parts)}"


def load_settings() -> Settings:
    """Build :class:`Settings`, reporting a validation failure by message only.

    Matches the previous fail-at-import behaviour (an invalid configuration
    still stops startup here) but raises a sanitised
    :class:`kaleta.exceptions.ValidationError` instead of the bare pydantic
    error. The sanitised message is captured inside the ``except`` block and
    raised *after* leaving it, so the pydantic exception — which still holds
    the raw ``input`` values on its ``errors()`` — is not attached to our error
    at all (neither ``__cause__`` nor ``__context__``), rather than merely
    hidden from traceback rendering by ``from None``.
    """
    try:
        return Settings()
    except PydanticValidationError as exc:
        message = _format_settings_error(exc)
    raise ValidationError(message)


settings = load_settings()
