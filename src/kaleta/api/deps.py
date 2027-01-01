# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import math
from collections.abc import AsyncGenerator
from contextlib import suppress
from dataclasses import replace
from typing import TYPE_CHECKING, NoReturn, TypeVar

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.auth.csrf import CSRF_HEADER, RequestSource, csrf_token_matches
from kaleta.auth.session import (
    BrowserSession,
    authenticated_user_id,
    password_set_by_admin,
    session_csrf_token,
    session_data_key,
    session_family_current,
    session_log_ref,
    session_tenant,
    touch_session,
    user_id_from_request,
)
from kaleta.auth.step_up import StepUp
from kaleta.config import settings
from kaleta.crypto import key_ring, tenant_member_ref
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import TenantContext, current_tenant, set_tenant
from kaleta.db.types import set_data_key
from kaleta.exceptions import ForbiddenError, TenantLockedError, UnauthorizedError
from kaleta.models.tenant import TenantStatus
from kaleta.observability import bind_session_id
from kaleta.services.api_token_service import (
    ApiTokenService,
    env_token_membership,
    is_env_token,
)
from kaleta.services.tenant_service import TenantService

if TYPE_CHECKING:
    from kaleta.crypto import DataKey

T = TypeVar("T")

_bearer_scheme = HTTPBearer(auto_error=False)
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


# ── Family (tenant) ──────────────────────────────────────────────────────────


async def resolve_request_tenant(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> None:
    """Pick the tenant schema before any session for this request is opened.

    Every session dependency depends on this, and FastAPI runs it once per
    request, ahead of the first of them. A bearer token names its tenant in its
    prefix (``kt_<tenant>_<secret>``), so the schema is known before the token
    is hashed and looked up there; a cookie session carries its tenant.

    A request that presents a bearer token is judged by that token alone — no
    falling back to the cookie, which could belong to a different tenant than
    the one the token's prefix just picked. A request that resolves to no
    tenant is refused here with 401; were a route ever to open a session
    without passing through this, the session proxy refuses with a 500.
    """
    set_tenant(None)
    if credentials is not None and credentials.scheme.lower() == "bearer":
        tenant_id = ApiTokenService.tenant_id_from_token(credentials.credentials)
        if tenant_id is None:
            if is_env_token(credentials.credentials):
                await _resolve_env_token_tenant()
                return
            _unauthorized("Invalid API token")
        async with AsyncSessionFactory.public() as public:
            tenant = await TenantService(public).get_tenant(tenant_id)
        if tenant is None or tenant.status is not TenantStatus.ACTIVE:
            _unauthorized("Invalid API token")
        set_tenant(TenantContext(tenant_id=tenant.id, schema=tenant.schema_name))
        return
    await _require_active_session_family(request)
    # Sets the tenant from the cookie session (and says no to an expired or
    # revoked one) — the same call the cookie branch below repeats.
    if await authenticated_user_id(request) is None:
        _unauthorized()


async def _require_active_session_family(request: Request) -> None:
    """A cookie session is served only while its family is ``ACTIVE``, as a token is.

    And only in the schema the registry has for it now (``session_family_current``).
    Asked after the session's expiry, and before its revocation: that watermark
    is read from the family's schema, which a deleted or moved family no longer has.
    """
    if user_id_from_request(request) is None:
        _unauthorized()
    session_family = session_tenant()
    if session_family is None or not await session_family_current(session_family):
        _unauthorized()


async def _resolve_env_token_tenant() -> None:
    """``KALETA_API_TOKEN``: the instance administrator, in their family."""
    async with AsyncSessionFactory.public() as public:
        membership = await env_token_membership(public)
    if membership is None or membership.tenant.status is not TenantStatus.ACTIVE:
        _unauthorized("Invalid API token")
    set_tenant(membership.context())


# ── Database session ──────────────────────────────────────────────────────────


async def get_session(
    _tenant: None = Depends(resolve_request_tenant),
) -> AsyncGenerator[AsyncSession]:
    async with AsyncSessionFactory() as session:
        yield session


async def get_public_session() -> AsyncGenerator[AsyncSession]:
    """A session with no tenant schema — health probes and the registry."""
    async with AsyncSessionFactory.public() as session:
        yield session


def _unauthorized(message: str = "Authentication required") -> NoReturn:
    raise UnauthorizedError(message)


async def get_current_user_id(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_session),
) -> int:
    """Resolve the authenticated user from a bearer token or UI session cookie.

    A session cookie may write too, when the request proves that our own page
    sent it: the same origin, and the session's CSRF token (``_require_own_page``).
    A request with a bearer token is judged by that token alone and needs neither,
    because a browser never adds one by itself.
    """
    if credentials is not None and credentials.scheme.lower() == "bearer":
        user_id = await ApiTokenService(session).authenticate_bearer(credentials.credentials)
        if user_id is not None:
            ctx = current_tenant()
            if ctx is not None:
                # New rows this request creates are attributed to the token's owner.
                set_tenant(replace(ctx, member_user_id=user_id))
            _bind_bearer_data_key(user_id)
            return user_id
        # `session` belongs to the family this token's prefix named; the
        # cookie, if any, may be somebody else's. See resolve_request_tenant.
        _unauthorized("Invalid API token")

    # Bearer tokens never reach this: they have their own revocation.
    session_user_id = await _cookie_user_id(request)
    _bind_data_key(session_data_key())
    # Last: a request refused above, a locked one included, is not activity.
    _record_activity()
    return session_user_id


async def get_browser_user_id(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    _session: AsyncSession = Depends(get_session),
) -> int:
    """The member behind a browser session, whether or not their data is unlocked.

    For a route about the session itself, so a bearer token is refused even
    when it is valid: it has no session.
    """
    if credentials is not None and credentials.scheme.lower() == "bearer":
        _unauthorized("A browser session is required")
    user_id = await _cookie_user_id(request)
    _record_activity()
    return user_id


async def _cookie_user_id(request: Request) -> int:
    """The member the session cookie names, once the request may act for them.

    The family's status was checked before the database session was opened
    (``resolve_request_tenant``). Activity and the data key are the caller's.
    """
    user_id = await authenticated_user_id(request)
    if user_id is None:
        _unauthorized()
    if _password_pending():
        # The page guard holds such a session on /change-password; the API
        # is past that guard, so it says no here (KAL-ADM-009).
        _unauthorized("Choose your own password in the browser first.")
    if request.method.upper() not in _SAFE_METHODS:
        _require_own_page(request)
    # From here the request's log lines go to this browser's ring buffer, where
    # a problem report it files may attach them (``POST /bug-reports``).
    # Also on the request: NiceGUI's middleware runs the route in a task of its
    # own, so the handler of an unhandled exception does not see this binding.
    ref = session_log_ref()
    bind_session_id(ref)
    request.state.session_ref = ref
    return user_id


def _require_own_page(request: Request) -> None:
    """Refuse a cookie write our own page did not send (``kaleta.auth.csrf``)."""
    if not RequestSource.from_headers(request.headers).is_same_origin(settings.public_url):
        raise ForbiddenError(
            "This request did not come from Kaleta's own page.", code="cross_origin"
        )
    if not csrf_token_matches(request.headers.getlist(CSRF_HEADER), session_csrf_token()):
        raise ForbiddenError(
            f"The {CSRF_HEADER} header does not match this session. Read /api/v1/session again.",
            code="csrf_failed",
            message_key="errors.session.csrf_failed",
        )


def _record_activity() -> None:
    """Best-effort: storage trouble must not turn an accepted request into a 500.

    NiceGUI reports unusable storage as RuntimeError, KeyError or
    AssertionError, the same set ``authenticated_user_id`` treats as "no session".
    """
    with suppress(RuntimeError, KeyError, AssertionError):
        touch_session()


def _password_pending() -> bool:
    with suppress(RuntimeError, KeyError, AssertionError):
        return password_set_by_admin()
    return False


def _bind_data_key(data_key: DataKey | None) -> None:
    """Work under ``data_key`` for the rest of this request, or answer ``423``."""
    if not settings.encryption_enabled:
        return
    if data_key is None:
        raise TenantLockedError(
            "Your data is locked. Sign in to Kaleta in the browser and unlock it "
            "with your data passphrase."
        )
    set_data_key(data_key)


def _bind_bearer_data_key(user_id: int) -> None:
    """A token cannot unlock: it rides on a session its member has unlocked.

    Any live unlock by the token's owner will do (``KeyRing.for_member``) —
    the plan's documented limitation, until a token-scoped unlock exists.
    """
    if not settings.encryption_enabled:
        return
    ctx = current_tenant()
    if ctx is None:
        # resolve_request_tenant set it; without one there is no member to ride on.
        _bind_data_key(None)
        return
    entry = key_ring.for_member(tenant_member_ref(ctx.tenant_id, user_id))
    _bind_data_key(entry.data_key if entry is not None else None)


async def is_bearer_request(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> bool:
    """Whether the request is judged by a bearer token rather than a browser session."""
    return credentials is not None and credentials.scheme.lower() == "bearer"


async def require_fresh_step_up(
    browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> int:
    """For a route that needs a fresh step-up: the browser session's member, or 403.

    Cookie session only (a bearer token is 401), the data unlocked (else 423), and
    ``StepUp.require``: 403 ``step_up_required`` while a code is due.
    """
    await StepUp(session, browser_user_id).require()
    return browser_user_id


async def require_api_auth(user_id: int = Depends(get_current_user_id)) -> int:
    """Router-level dependency that enforces authentication on /api/v1/*."""
    return user_id


async def get_member_language(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    _user_id: int = Depends(get_current_user_id),
) -> str:
    """The language the pages of this browser session are in; English for a bearer token.

    For names the server writes into the family's data. A bearer token has no session,
    and a cookie sent beside it may be somebody else's.
    """
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return "en"
    current = BrowserSession.current()
    return current.language if current is not None else "en"


# ── Pagination ────────────────────────────────────────────────────────────────


class PaginationParams:
    def __init__(
        self,
        page: int = Query(1, ge=1, description="Page number (1-based)"),
        page_size: int = Query(50, ge=1, le=200, description="Items per page"),
    ) -> None:
        self.page = page
        self.page_size = page_size
        self.offset = (page - 1) * page_size


class PagedResponse[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def build(cls, items: list[T], total: int, params: PaginationParams) -> PagedResponse[T]:
        return cls(
            items=items,
            total=total,
            page=params.page,
            page_size=params.page_size,
            pages=max(1, math.ceil(total / params.page_size)),
        )
