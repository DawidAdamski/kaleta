# SPDX-License-Identifier: AGPL-3.0-or-later
"""The session key share across replicas: Valkey keeps it wrapped, the browser holds the share.

``kaleta.crypto.session_share`` wraps a data key; ``KeyRing.bind`` and
``KeyRing.rebuild`` file and read it. This module is the web and Valkey side:

- :class:`RedisSharedUnlocks` keeps the wrapped keys and the epochs in Valkey;
  :func:`install_key_share` attaches it to the process's ``key_ring`` when
  ``KALETA_REDIS_URL`` is set (no Valkey: nothing is shared, as before).
- An unlock runs over the websocket, where no cookie can be set, so the unlock
  page navigates through :data:`UNLOCK_BIND_PATH` with a single-use nonce
  (:func:`unlock_destination`) — the same pattern as ``SESSION_ROTATE_PATH``.
  That request makes the share, binds the key under it and sets the cookie.
- :func:`rebuild_from_request` is what a replica that does not hold a
  session's key tries before it calls the session locked.
"""

from __future__ import annotations

import logging
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import cache
from typing import TYPE_CHECKING
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from nicegui import app

from kaleta.auth.redirects import safe_redirect
from kaleta.config import settings
from kaleta.crypto import Unlocked, key_ring
from kaleta.crypto.keyring import Epochs, SharedUnlocksUnavailableError
from kaleta.crypto.session_share import (
    WrappedKey,
    cookie_attributes,
    cookie_name,
    decode_share,
    derive_pepper,
    encode_share,
    new_share,
)

if TYPE_CHECKING:
    from redis import Redis

log = logging.getLogger(__name__)

UNLOCK_BIND_PATH = "/auth/unlock/bind"
#: The navigation is immediate; this only has to outlast a slow phone.
BIND_NONCE_TTL_SECONDS = 60
SESSION_BIND_NONCE = "unlock_bind_nonce"
SESSION_BIND_AT = "unlock_bind_at"

_PREFIX = "kaleta:"
_SEE_OTHER = 303
#: A bound key outlives neither the session's idle limit nor, without one, a day.
_FALLBACK_TTL_SECONDS = 24 * 3600


class RedisSharedUnlocks:
    """``SharedUnlocks`` in Valkey.

    ``kaleta:keyshare:<storage id>`` holds a wrapped key with the bound TTL;
    ``kaleta:keyepoch:tenant:<id>`` and ``kaleta:keyepoch:member:<ref>`` are
    plain counters (absent reads as 0); ``kaleta:keylocked:<storage id>``
    marks a session locked on some replica, so the others drop it too. Every ``redis`` error becomes
    :class:`SharedUnlocksUnavailableError`, which ``KeyRing`` reads as locked.
    """

    def __init__(self, *, url: str | None = None, client: Redis | None = None) -> None:
        if url is None and client is None:
            msg = "RedisSharedUnlocks needs a url or a client"
            raise ValueError(msg)
        self._url = url
        self._client = client

    def _redis(self) -> Redis:
        if self._client is None:
            from redis import Redis

            if self._url is None:
                msg = "RedisSharedUnlocks needs a url or a client"
                raise ValueError(msg)
            self._client = Redis.from_url(self._url, socket_connect_timeout=2, socket_timeout=2)
        return self._client

    @staticmethod
    def _share_key(session_key: str) -> str:
        return f"{_PREFIX}keyshare:{session_key}"

    @staticmethod
    def _tenant_key(tenant_id: int) -> str:
        return f"{_PREFIX}keyepoch:tenant:{tenant_id}"

    @staticmethod
    def _member_key(member_ref: str) -> str:
        return f"{_PREFIX}keyepoch:member:{member_ref}"

    def save(self, session_key: str, wrapped: WrappedKey, ttl_seconds: int) -> None:
        with _unavailable_on_error():
            self._redis().set(
                self._share_key(session_key), wrapped.to_json(), ex=max(1, ttl_seconds)
            )

    def load(self, session_key: str) -> WrappedKey | None:
        with _unavailable_on_error():
            raw = self._redis().get(self._share_key(session_key))
        if raw is None:
            return None
        return WrappedKey.from_json(raw, session_key)

    def delete(self, session_key: str) -> None:
        with _unavailable_on_error():
            self._redis().delete(self._share_key(session_key))

    def epochs(self, tenant_id: int, member_ref: str) -> Epochs:
        with _unavailable_on_error():
            tenant, member = self._redis().mget(
                self._tenant_key(tenant_id), self._member_key(member_ref)
            )
        return int(tenant or 0), int(member or 0)

    def bump_tenant(self, tenant_id: int) -> None:
        with _unavailable_on_error():
            self._redis().incr(self._tenant_key(tenant_id))

    def bump_member(self, member_ref: str) -> None:
        with _unavailable_on_error():
            self._redis().incr(self._member_key(member_ref))

    @staticmethod
    def _locked_key(session_key: str) -> str:
        return f"{_PREFIX}keylocked:{session_key}"

    def state(self, tenant_id: int, member_ref: str, session_key: str) -> tuple[Epochs, bool]:
        with _unavailable_on_error():
            tenant, member, locked = self._redis().mget(
                self._tenant_key(tenant_id),
                self._member_key(member_ref),
                self._locked_key(session_key),
            )
        return (int(tenant or 0), int(member or 0)), locked is not None

    def mark_locked(self, session_key: str, ttl_seconds: int) -> None:
        with _unavailable_on_error():
            self._redis().set(self._locked_key(session_key), b"1", ex=max(1, ttl_seconds))

    def clear_locked(self, session_key: str) -> None:
        with _unavailable_on_error():
            self._redis().delete(self._locked_key(session_key))


@contextmanager
def _unavailable_on_error() -> Iterator[None]:
    """Turn a ``redis`` error into :class:`SharedUnlocksUnavailableError`."""
    from redis.exceptions import RedisError

    try:
        yield
    except RedisError as exc:
        raise SharedUnlocksUnavailableError(str(exc)) from exc


def install_key_share() -> None:
    """Share bound unlocks through Valkey when ``KALETA_REDIS_URL`` is set."""
    if settings.encryption_enabled and settings.redis_url:
        key_ring.attach_shared(RedisSharedUnlocks(url=settings.redis_url))
        log.info("Unlocks are bound to a browser-held key share in Valkey")


@cache
def _pepper_for(secret_key: str) -> bytes:
    return derive_pepper(secret_key)


def pepper() -> bytes:
    return _pepper_for(settings.secret_key)


def bound_ttl_seconds() -> int:
    """How long a bound key lives: the idle limit, else the session TTL, else a day."""
    hours = settings.session_idle_hours or settings.session_ttl_hours
    return int(hours * 3600) if hours > 0 else _FALLBACK_TTL_SECONDS


def key_cookie_name() -> str:
    return cookie_name(secure=settings.session_cookie_secure)


# ── The bind hop ─────────────────────────────────────────────────────────────


def unlock_destination(target: str) -> str:
    """Where an unlock handler navigates once the key is in this replica's ring.

    Through the bind hop when unlocks are shared, straight to ``target`` when not.
    """
    if not key_ring.shares:
        return target
    nonce = secrets.token_urlsafe(32)
    app.storage.user[SESSION_BIND_NONCE] = nonce
    app.storage.user[SESSION_BIND_AT] = datetime.now(UTC).isoformat()
    return f"{UNLOCK_BIND_PATH}?nonce={nonce}&redirect_to={quote(target, safe='/')}"


def _consume_bind_nonce(given: str) -> bool:
    stored = app.storage.user.get(SESSION_BIND_NONCE)
    if not isinstance(stored, str) or not given or not secrets.compare_digest(stored, given):
        return False
    stamped = app.storage.user.pop(SESSION_BIND_AT, None)
    app.storage.user.pop(SESSION_BIND_NONCE, None)
    try:
        at = datetime.fromisoformat(str(stamped))
    except ValueError:
        return False
    return datetime.now(UTC) - at <= timedelta(seconds=BIND_NONCE_TTL_SECONDS)


def build_key_share_router() -> APIRouter:
    router = APIRouter()

    @router.get(UNLOCK_BIND_PATH, include_in_schema=False)
    async def bind_unlock(
        request: Request, nonce: str = "", redirect_to: str = "/"
    ) -> RedirectResponse:
        response = RedirectResponse(safe_redirect(redirect_to), status_code=_SEE_OTHER)
        if not _consume_bind_nonce(nonce):
            log.info("Unlock bind refused: no valid nonce")
            return response
        session_key = request.session.get("id")
        if session_key is None:
            return response
        share = new_share()
        try:
            bound = key_ring.bind(
                str(session_key), share, pepper(), ttl_seconds=bound_ttl_seconds(), now=time.time()
            )
        except SharedUnlocksUnavailableError:
            log.warning("Shared key store unreachable: this unlock stays on one replica")
            return response
        if bound:
            attrs = cookie_attributes(secure=settings.session_cookie_secure)
            response.set_cookie(
                cookie_name(secure=attrs.secure),
                encode_share(share),
                secure=attrs.secure,
                httponly=attrs.httponly,
                samesite=attrs.samesite,
                path=attrs.path,
            )
        return response

    return router


def register_key_share_routes() -> None:
    app.include_router(build_key_share_router())


# ── Rebuilding on another replica ────────────────────────────────────────────


def rebuild_from_request(request: Request | None, session_key: str | None) -> Unlocked | None:
    """The unlock this browser's key cookie rebuilds here, or ``None`` (locked)."""
    if request is None or session_key is None or not key_ring.shares:
        return None
    raw = request.cookies.get(key_cookie_name())
    share = decode_share(raw) if raw else None
    if share is None:
        return None
    return key_ring.rebuild(
        session_key, share, pepper(), ttl_seconds=bound_ttl_seconds(), now=time.time()
    )
