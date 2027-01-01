# SPDX-License-Identifier: AGPL-3.0-or-later
"""Server-side session state stored in NiceGUI ``app.storage.user``."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Literal
from urllib.parse import quote
from uuid import uuid4

from nicegui import app, ui
from nicegui.storage import request_contextvar
from starlette.requests import Request

from kaleta.auth.csrf import derive_csrf_token
from kaleta.auth.key_share import rebuild_from_request
from kaleta.auth.ledger_preferences import LedgerPreferenceStore
from kaleta.auth.revocation_cache import revocation_cache
from kaleta.auth.settings_preferences import SettingsPreferenceStore
from kaleta.config import settings
from kaleta.core.weeks import WeekStartMode
from kaleta.crypto import key_ring, tenant_member_ref
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import TenantContext, set_tenant
from kaleta.models.tenant import TenantStatus
from kaleta.schemas.account import (
    ACCOUNT_GROUP_KEY,
    DEFAULT_ACCOUNT_CURRENCY,
    OFFERED_CURRENCIES,
    AccountGrouping,
)
from kaleta.schemas.ledger_preferences import LedgerGrouping, LedgerPageSize, UpcomingDays
from kaleta.services.dedupe_service import duplicate_window_days, payee_max_distance
from kaleta.services.import_preferences import ImportPreferences
from kaleta.services.planned_transaction_service import overdue_window_days
from kaleta.services.subscription_service import detector_window_days
from kaleta.services.tenant_service import TenantService

if TYPE_CHECKING:
    from kaleta.config.settings import Settings
    from kaleta.crypto import DataKey
    from kaleta.schemas.identity import MfaRequired
    from kaleta.services.hosted_mfa_service import HostedEnrolment

logger = logging.getLogger(__name__)

#: Our own name rather than Starlette's ``session``, so two NiceGUI apps on one
#: host do not overwrite each other's cookie.
SESSION_COOKIE_NAME = "kaleta_session"

#: How long a password-accepted session may sit in front of the code prompt.
#: Here rather than beside the service's step-up window: it is a fact about a
#: session, and importing the service for it would pull pyotp, qrcode and
#: cryptography into every module that wants to ask who is logged in.
MFA_CHALLENGE_TTL_MINUTES = 10

SESSION_AUTHENTICATED = "authenticated"
SESSION_USER_ID = "user_id"
SESSION_USERNAME = "username"
SESSION_LOGIN_AT = "login_at"
#: When this session last made a request, for the idle timeout.
SESSION_LAST_SEEN_AT = "last_seen_at"
#: When this session changed a credential itself — and so bumped the user's
#: revocation watermark while standing in front of it. Kept apart from
#: ``SESSION_LOGIN_AT`` on purpose: moving the login stamp would also restart
#: the absolute TTL, and changing a setting must not buy a session more life.
SESSION_REVALIDATED_AT = "revalidated_at"

#: Which family this session works in, and who
#: the identity provider said signed in. None of it is secret — the storage is
#: server-side and keyed by a signed cookie — and none of it may ever be: this
#: dict is written to disk (or Redis) by NiceGUI.
SESSION_TENANT_ID = "tenant_id"
SESSION_TENANT_SCHEMA = "tenant_schema"
SESSION_AUTH_SUBJECT = "auth_subject"
SESSION_EMAIL = "email"
_TENANT_KEYS = (SESSION_TENANT_ID, SESSION_TENANT_SCHEMA, SESSION_AUTH_SUBJECT, SESSION_EMAIL)

#: ``touch_session()`` rewrites the activity stamp at most this often. Every
#: write to ``app.storage.user`` is a file write, so a busy session costs one
#: per five minutes rather than one per request — and may therefore end up to
#: five minutes before its idle window strictly would.
IDLE_TOUCH_INTERVAL_SECONDS = 300

#: Why ``session_expiry_reason()`` ended a session.
SessionExpiry = Literal["ttl", "idle"]

#: When the second factor was last proved, for step-up on sensitive actions.
SESSION_MFA_VERIFIED_AT = "mfa_verified_at"

#: Stamped at sign-in (``kaleta.auth.admin``): this login is an instance
#: administrator, so the navigation offers ``/admin``. A hint only — the page
#: and every action ask the registry again.
SESSION_INSTANCE_ADMIN = "instance_admin"
#: The login's password was set by an administrator: every page goes to
#: ``/change-password`` until its owner picks a new one.
SESSION_SET_BY_ADMIN = "set_by_admin"
#: When the administrator last proved their password for ``/admin`` actions.
SESSION_ADMIN_STEP_UP_AT = "admin_step_up_at"

#: A password was accepted but the second factor has not been given yet: a
#: reference into :data:`hosted_mfa_challenges`, never the challenge itself —
#: that holds the provider's ``aal1`` token, and this dict is written to disk
#: or Redis. The session deliberately carries no ``SESSION_AUTHENTICATED``
#: while this is set, so every guard in the app — UI middleware and the API
#: cookie path alike — sees a pending session as no session at all.
SESSION_HOSTED_MFA_REF = "hosted_mfa_ref"
SESSION_HOSTED_MFA_AT = "hosted_mfa_at"

_MFA_PENDING_KEYS = (SESSION_HOSTED_MFA_REF, SESSION_HOSTED_MFA_AT)

#: A hosted two-factor setup waiting on its confirming code: a reference into
#: :data:`hosted_enrolments`, for the same reason as ``SESSION_HOSTED_MFA_REF``.
SESSION_HOSTED_ENROLMENT_REF = "hosted_enrolment_ref"

#: How long a hosted two-factor setup waits for its confirming code.
HOSTED_ENROLMENT_TTL_MINUTES = 15

#: Everything that says who this browser is. Whatever is not in here — theme,
#: language, dashboard layout — is a per-browser preference and moves across a
#: rotation; everything in here is dropped by it.
_AUTH_KEYS = (
    SESSION_AUTHENTICATED,
    SESSION_USER_ID,
    SESSION_USERNAME,
    SESSION_LOGIN_AT,
    SESSION_LAST_SEEN_AT,
    SESSION_REVALIDATED_AT,
    SESSION_MFA_VERIFIED_AT,
    SESSION_INSTANCE_ADMIN,
    SESSION_SET_BY_ADMIN,
    SESSION_ADMIN_STEP_UP_AT,
    *_TENANT_KEYS,
    *_MFA_PENDING_KEYS,
    SESSION_HOSTED_ENROLMENT_REF,
)


#: The path every finished login and every logout passes through, so that the
#: browser leaves it holding a storage id nobody could have planted beforehand.
SESSION_ROTATE_PATH = "/auth/session/rotate"
#: How long the nonce the handler stamps stays good. The navigation is
#: immediate; this only has to outlast a slow phone.
ROTATE_NONCE_TTL_SECONDS = 60

#: A single-use proof that the navigation to ``SESSION_ROTATE_PATH`` came from
#: the handler that just authenticated (or just signed out) this browser.
SESSION_ROTATE_NONCE = "rotate_nonce"
SESSION_ROTATE_AT = "rotate_at"
#: ``"login"`` or ``"logout"`` — a nonce stamped for one cannot finish the other.
SESSION_ROTATE_PURPOSE = "rotate_purpose"
#: Who the login is for. Parked here rather than written as
#: ``SESSION_AUTHENTICATED``: the id the browser holds before rotation is the
#: one an attacker could have planted, so it is never authenticated at all.
SESSION_ROTATE_USER_ID = "rotate_user_id"
SESSION_ROTATE_USERNAME = "rotate_username"
SESSION_ROTATE_MFA_VERIFIED = "rotate_mfa_verified"
SESSION_ROTATE_TENANT_ID = "rotate_tenant_id"
SESSION_ROTATE_TENANT_SCHEMA = "rotate_tenant_schema"
SESSION_ROTATE_AUTH_SUBJECT = "rotate_auth_subject"
SESSION_ROTATE_EMAIL = "rotate_email"

_ROTATE_KEYS = (
    SESSION_ROTATE_NONCE,
    SESSION_ROTATE_AT,
    SESSION_ROTATE_PURPOSE,
    SESSION_ROTATE_USER_ID,
    SESSION_ROTATE_USERNAME,
    SESSION_ROTATE_MFA_VERIFIED,
    SESSION_ROTATE_TENANT_ID,
    SESSION_ROTATE_TENANT_SCHEMA,
    SESSION_ROTATE_AUTH_SUBJECT,
    SESSION_ROTATE_EMAIL,
)

#: Why a nonce was stamped.
RotatePurpose = Literal["login", "logout"]


@dataclass(frozen=True)
class SessionTenant:
    """The account a hosted sign-in resolved to, and who signed in."""

    tenant_id: int
    schema: str
    auth_subject: str
    email: str

    @classmethod
    def read(
        cls, id_key: str, schema_key: str, subject_key: str, email_key: str
    ) -> SessionTenant | None:
        """The tenant stored under these four session keys, if all are there and sane."""
        raw = [app.storage.user.get(key) for key in (id_key, schema_key, subject_key, email_key)]
        if any(value is None for value in raw):
            return None
        try:
            return cls(
                tenant_id=int(str(raw[0])),
                schema=str(raw[1]),
                auth_subject=str(raw[2]),
                email=str(raw[3]),
            )
        except (TypeError, ValueError):
            return None


def is_authenticated() -> bool:
    return bool(app.storage.user.get(SESSION_AUTHENTICATED, False))


def login_session(*, user_id: int, username: str, tenant: SessionTenant | None = None) -> None:
    # A finished login leaves no half-finished one behind it — and no
    # step-up stamp either. Every path that un-authenticates today goes
    # through `logout_session()`, which pops it, so this is belt and braces;
    # it is also the asymmetry a future "switch user" would quietly turn
    # into a free ten-minute step-up window on somebody else's session.
    clear_mfa_challenge()
    app.storage.user.pop(SESSION_MFA_VERIFIED_AT, None)
    app.storage.user[SESSION_AUTHENTICATED] = True
    app.storage.user[SESSION_USER_ID] = user_id
    app.storage.user[SESSION_USERNAME] = username
    for key in _TENANT_KEYS:
        app.storage.user.pop(key, None)
    if tenant is not None:
        app.storage.user[SESSION_TENANT_ID] = tenant.tenant_id
        app.storage.user[SESSION_TENANT_SCHEMA] = tenant.schema
        app.storage.user[SESSION_AUTH_SUBJECT] = tenant.auth_subject
        app.storage.user[SESSION_EMAIL] = tenant.email
    now = datetime.now(UTC).isoformat()
    app.storage.user[SESSION_LOGIN_AT] = now
    app.storage.user[SESSION_LAST_SEEN_AT] = now


def finish_login(
    *,
    user_id: int,
    username: str,
    target: str,
    mfa_verified: bool = False,
    tenant: SessionTenant | None = None,
) -> None:
    """End a login handler: park the user, stamp a nonce, go and rotate.

    Runs over the websocket, where no cookie can be set, so the login itself is
    completed by ``SESSION_ROTATE_PATH`` on the HTTP request that follows —
    under a storage id issued there, never under the one the browser came with.
    """
    ui.navigate.to(
        park_login(
            user_id=user_id,
            username=username,
            target=target,
            mfa_verified=mfa_verified,
            tenant=tenant,
        )
    )


def park_login(
    *,
    user_id: int,
    username: str,
    target: str,
    mfa_verified: bool = False,
    tenant: SessionTenant | None = None,
) -> str:
    """Park the user and stamp a nonce; return the rotation URL to go to.

    ``finish_login`` navigates there over the websocket. A plain HTTP page that
    completes a login (the magic-link landing page) redirects there instead —
    the same single hop through ``SESSION_ROTATE_PATH`` either way.
    """
    clear_mfa_challenge()
    nonce = stamp_rotation_nonce("login")
    app.storage.user[SESSION_ROTATE_USER_ID] = user_id
    app.storage.user[SESSION_ROTATE_USERNAME] = username
    app.storage.user[SESSION_ROTATE_MFA_VERIFIED] = mfa_verified
    if tenant is not None:
        app.storage.user[SESSION_ROTATE_TENANT_ID] = tenant.tenant_id
        app.storage.user[SESSION_ROTATE_TENANT_SCHEMA] = tenant.schema
        app.storage.user[SESSION_ROTATE_AUTH_SUBJECT] = tenant.auth_subject
        app.storage.user[SESSION_ROTATE_EMAIL] = tenant.email
    return f"{SESSION_ROTATE_PATH}?nonce={nonce}&redirect_to={quote(target, safe='/')}"


def finish_logout() -> None:
    """End the session now, then send the browser off to get a fresh id."""
    logout_session()
    nonce = stamp_rotation_nonce("logout")
    ui.navigate.to(f"{SESSION_ROTATE_PATH}?nonce={nonce}&logout=1")


def stamp_rotation_nonce(purpose: RotatePurpose) -> str:
    """Store a fresh single-use nonce in the current bucket and return it."""
    for key in _ROTATE_KEYS:
        app.storage.user.pop(key, None)
    nonce = secrets.token_urlsafe(32)
    app.storage.user[SESSION_ROTATE_NONCE] = nonce
    app.storage.user[SESSION_ROTATE_AT] = datetime.now(UTC).isoformat()
    app.storage.user[SESSION_ROTATE_PURPOSE] = purpose
    return nonce


@dataclass(frozen=True)
class PendingRotation:
    """What a consumed nonce was stamped for, read before the bucket is emptied."""

    purpose: RotatePurpose
    user_id: int | None
    username: str | None
    mfa_verified: bool
    tenant: SessionTenant | None = None


def consume_rotation_nonce(given: str, purpose: RotatePurpose) -> PendingRotation | None:
    """The rotation ``given`` authorises, or ``None``.

    A matching nonce is spent whatever else is wrong with it, so it cannot be
    replayed. A mismatch leaves the stored one alone: the stored one belongs to
    whoever holds the browser, and a guess at it must not be able to cancel it.
    """
    stored = app.storage.user.get(SESSION_ROTATE_NONCE)
    if not isinstance(stored, str) or not given or not secrets.compare_digest(stored, given):
        return None
    stamped_at = app.storage.user.get(SESSION_ROTATE_AT)
    stored_purpose = app.storage.user.get(SESSION_ROTATE_PURPOSE)
    raw_id = app.storage.user.get(SESSION_ROTATE_USER_ID)
    raw_name = app.storage.user.get(SESSION_ROTATE_USERNAME)
    mfa_verified = bool(app.storage.user.get(SESSION_ROTATE_MFA_VERIFIED, False))
    tenant = SessionTenant.read(
        SESSION_ROTATE_TENANT_ID,
        SESSION_ROTATE_TENANT_SCHEMA,
        SESSION_ROTATE_AUTH_SUBJECT,
        SESSION_ROTATE_EMAIL,
    )
    for key in _ROTATE_KEYS:
        app.storage.user.pop(key, None)
    stamp = _stamp(stamped_at)
    if stamp is None or datetime.now(UTC) - stamp > timedelta(seconds=ROTATE_NONCE_TTL_SECONDS):
        return None
    if stored_purpose != purpose:
        return None
    if purpose == "logout":
        return PendingRotation(purpose, None, None, mfa_verified=False)
    try:
        user_id = int(raw_id) if raw_id is not None else None
    except (TypeError, ValueError):
        user_id = None
    if user_id is None or raw_name is None:
        return None
    if tenant is None:
        # A login without its family would be a session no page can serve;
        # better no login than one that fails on every request.
        return None
    return PendingRotation(
        purpose, user_id, str(raw_name), mfa_verified=mfa_verified, tenant=tenant
    )


async def rotate_session_id(request: Request) -> None:
    """Move this browser onto a new storage id, taking its preferences along.

    Relies on how ``nicegui.storage`` resolves ``app.storage.user`` (pinned by
    ``tests/unit/auth/test_session_rotation.py``): ``RequestTrackingMiddleware``
    gives the session its ``request.session["id"]`` and creates that id's
    bucket; every later access looks the bucket up by that key again. So
    setting a new id and creating its bucket switches this request — and, once
    ``SessionMiddleware`` writes the cookie, the browser — to the new bucket.

    The old bucket is emptied, not deleted: its file stays until NiceGUI's own
    sweep, but it no longer says anything about anyone.
    """
    # Normally already this request, set by `RequestTrackingMiddleware`. Set
    # again so that `app.storage.user` below and the `request.session` written
    # below are guaranteed to be the same session whatever the caller.
    request_contextvar.set(request)
    # Dropped, never moved to the new id: whoever completes this rotation
    # may not be who unlocked under the old one.
    key_ring.lock(request.session.get("id"))
    old = app.storage.user
    snapshot = {k: v for k, v in old.items() if k not in _AUTH_KEYS and k not in _ROTATE_KEYS}
    old.clear()
    new_id = str(uuid4())
    # NiceGUI exposes no public API to mint a fresh user-storage slot; this
    # private helper is the only way to rotate the session id (SLF001).
    await app.storage._create_user_storage(new_id)  # noqa: SLF001
    request.session["id"] = new_id
    app.storage.user.update(snapshot)


async def sign_out_request(request: Request) -> None:
    """End the session and hand this browser a new storage id, in one request.

    ``finish_logout`` needs a second request for the id, because it runs over
    the websocket, where no cookie can be set. A plain request carries both.
    """
    logout_session()
    await rotate_session_id(request)


def touch_session() -> None:
    """Record activity, unless the stamp is younger than the touch interval."""
    last_seen = _stamp(app.storage.user.get(SESSION_LAST_SEEN_AT))
    now = datetime.now(UTC)
    if last_seen is not None and now - last_seen <= timedelta(seconds=IDLE_TOUCH_INTERVAL_SECONDS):
        return
    app.storage.user[SESSION_LAST_SEEN_AT] = now.isoformat()


def logout_session() -> None:
    # The data key goes with the session: a signed-out browser that signs in
    # again (as anyone) unlocks again.
    key_ring.lock(storage_session_key())
    drop_hosted_enrolment()
    for key in _AUTH_KEYS:
        app.storage.user.pop(key, None)


class HostedMfaChallenges:
    """Hosted sign-ins waiting on their code, in this process's memory only.

    The provider answers a right password with an ``aal1`` session whose token
    the code is later checked with, so it has to outlive the navigation from
    the password form to ``/login/mfa``. It must not be written where
    ``app.storage.user`` goes (a file, or Redis), so the session carries only a
    random reference into this store.

    Two consequences, both deliberate: a restart forgets every challenge (the
    prompt then says it took too long, and the password is asked again), and
    replicas need sticky sessions for the two pages to meet — which NiceGUI's
    websocket already demands.
    """

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = ttl_seconds
        self._items: dict[str, tuple[float, MfaRequired]] = {}

    def put(self, pending: MfaRequired) -> str:
        self._prune()
        ref = secrets.token_urlsafe(32)
        self._items[ref] = (time.monotonic(), pending)
        return ref

    def get(self, ref: str) -> MfaRequired | None:
        self._prune()
        item = self._items.get(ref)
        return item[1] if item is not None else None

    def drop(self, ref: str) -> None:
        self._items.pop(ref, None)

    def _prune(self) -> None:
        cutoff = time.monotonic() - self._ttl
        for ref in [ref for ref, (born, _) in self._items.items() if born < cutoff]:
            del self._items[ref]


hosted_mfa_challenges = HostedMfaChallenges(MFA_CHALLENGE_TTL_MINUTES * 60)


class HostedEnrolments:
    """Hosted two-factor setups waiting on their confirming code, in memory only.

    The provider's answer to a setup carries an ``aal1`` token the confirming
    code is checked with, so it must outlive the request that began it and must
    not reach ``app.storage.user``, like :class:`HostedMfaChallenges`. Each setup is
    bound to its member's ``tenant_member_ref`` (a user id is unique only within a
    family), a member has at most one, and it goes at sign-out, when it is
    replaced, when it is confirmed, or after the TTL, whichever comes first.
    """

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = ttl_seconds
        self._items: dict[str, tuple[float, str, HostedEnrolment]] = {}

    def put(self, member: str, enrolment: HostedEnrolment) -> tuple[str, list[HostedEnrolment]]:
        """Keep ``enrolment`` for ``member``; its reference, and the setups it replaced."""
        self.prune()
        replaced = [ref for ref, (_, owner, _) in self._items.items() if owner == member]
        dropped = [self._items.pop(ref)[2] for ref in replaced]
        ref = secrets.token_urlsafe(32)
        self._items[ref] = (time.monotonic(), member, enrolment)
        return ref, dropped

    def get(self, ref: str, member: str) -> HostedEnrolment | None:
        self.prune()
        item = self._items.get(ref)
        return item[2] if item is not None and item[1] == member else None

    def take(self, ref: str, member: str) -> HostedEnrolment | None:
        """Claim the setup: whoever takes it is the only one who may use it."""
        found = self.get(ref, member)
        if found is not None:
            del self._items[ref]
        return found

    def restore(self, ref: str, member: str, enrolment: HostedEnrolment) -> None:
        """Put back a setup taken by a confirm that did not finish, unless replaced meanwhile."""
        if any(owner == member for _, owner, _ in self._items.values()):
            return
        self._items[ref] = (time.monotonic(), member, enrolment)

    def drop(self, ref: str) -> None:
        self._items.pop(ref, None)

    def prune(self) -> None:
        cutoff = time.monotonic() - self._ttl
        for ref in [ref for ref, (born, _, _) in self._items.items() if born < cutoff]:
            del self._items[ref]


hosted_enrolments = HostedEnrolments(HOSTED_ENROLMENT_TTL_MINUTES * 60)


def park_hosted_enrolment(member: str, enrolment: HostedEnrolment) -> list[HostedEnrolment]:
    """Keep a hosted setup for its confirming code; the setups of ``member`` it replaced.

    The bucket gets a random reference, never the setup: it holds the provider's
    ``aal1`` token.
    """
    ref, replaced = hosted_enrolments.put(member, enrolment)
    app.storage.user[SESSION_HOSTED_ENROLMENT_REF] = ref
    return replaced


def drop_hosted_enrolment() -> None:
    """Forget this session's hosted setup, if it has one (sign-out)."""
    ref = app.storage.user.pop(SESSION_HOSTED_ENROLMENT_REF, None)
    if isinstance(ref, str):
        hosted_enrolments.drop(ref)


def begin_hosted_mfa_challenge(pending: MfaRequired) -> str:
    """Park a sign-in (``aal1``, or a local factor) in front of the code prompt.

    Returns the challenge reference. The caller hands it to ``/login/mfa`` in
    the URL (``?c=<ref>``) so the page does not depend on the ``app.storage.user``
    write below having been flushed before the navigation re-reads it — a
    deferred ``FilePersistentDict`` write that loses a race with the storage
    prune under load (the ``/login/mfa`` bounce). The storage write stays as a
    belt-and-braces fallback for a path that does not carry the ref.
    """
    clear_mfa_challenge()
    ref = hosted_mfa_challenges.put(pending)
    app.storage.user[SESSION_HOSTED_MFA_REF] = ref
    app.storage.user[SESSION_HOSTED_MFA_AT] = datetime.now(UTC).isoformat()
    return ref


def adopt_hosted_mfa_challenge(ref: str) -> None:
    """Take a challenge ref handed to ``/login/mfa`` in the URL into this session.

    Writes the ref (and its stamp) into this session's ``app.storage.user`` when
    it names a live challenge — an in-process write the page then reads, with no
    cross-request file round-trip in between, so the hand-off cannot lose the
    ref to a deferred backup. A forged or expired ref names no challenge and is
    ignored, leaving storage untouched for the normal pending checks to answer.
    """
    if not ref or hosted_mfa_challenges.get(ref) is None:
        return
    app.storage.user[SESSION_HOSTED_MFA_REF] = ref
    app.storage.user[SESSION_HOSTED_MFA_AT] = datetime.now(UTC).isoformat()


def clear_mfa_challenge() -> None:
    ref = app.storage.user.get(SESSION_HOSTED_MFA_REF)
    if isinstance(ref, str):
        hosted_mfa_challenges.drop(ref)
    for key in _MFA_PENDING_KEYS:
        app.storage.user.pop(key, None)


def is_hosted_mfa_pending() -> bool:
    return app.storage.user.get(SESSION_HOSTED_MFA_REF) is not None


def hosted_mfa_pending() -> MfaRequired | None:
    """The hosted sign-in waiting on a code, or ``None`` (stale, restarted, or none)."""
    ref = app.storage.user.get(SESSION_HOSTED_MFA_REF)
    if not isinstance(ref, str):
        return None
    if not _within(app.storage.user.get(SESSION_HOSTED_MFA_AT), MFA_CHALLENGE_TTL_MINUTES):
        clear_mfa_challenge()
        return None
    pending = hosted_mfa_challenges.get(ref)
    if pending is None:
        clear_mfa_challenge()
    return pending


def session_tenant() -> SessionTenant | None:
    """The family this authenticated session works in."""
    if not app.storage.user.get(SESSION_AUTHENTICATED, False):
        return None
    return SessionTenant.read(
        SESSION_TENANT_ID, SESSION_TENANT_SCHEMA, SESSION_AUTH_SUBJECT, SESSION_EMAIL
    )


def session_tenant_context() -> TenantContext | None:
    """``TenantContext`` for the session bound to this request or UI event.

    Installed as the tenant resolver (``kaleta.db.tenant_context``), so it runs
    wherever a database session is opened — also outside any request, where
    there is no storage to read. Every failure to read one is "no tenant",
    which makes the session proxy refuse; it never guesses.
    """
    try:
        tenant = session_tenant()
        if tenant is None:
            return None
        raw_user = app.storage.user.get(SESSION_USER_ID)
        member_user_id = int(raw_user) if raw_user is not None else None
        return TenantContext(
            tenant_id=tenant.tenant_id,
            schema=tenant.schema,
            member_user_id=member_user_id,
            key_ring=session_data_key(),
        )
    except (RuntimeError, KeyError, AssertionError, TypeError, ValueError):
        return None


async def session_family_current(family: SessionTenant) -> bool:
    """True while the registry still has ``family`` as the session knew it.

    Present, ``ACTIVE``, and in the schema the session names. A family deleted,
    suspended, or a registry rebuilt under the cookie (the id now names another
    schema) fails, so the guards end the session before anything reads a schema
    that may not exist.
    """
    async with AsyncSessionFactory.public() as public:
        tenant = await TenantService(public).get_tenant(family.tenant_id)
    return (
        tenant is not None
        and tenant.status is TenantStatus.ACTIVE
        and tenant.schema_name == family.schema
    )


def storage_session_key() -> str | None:
    """This browser's storage id — what the ``key_ring`` files its unlock under.

    ``None`` outside a request or UI event. Never written anywhere: the id is
    already the cookie's, and the key ring lives in this process's memory.
    """
    request = request_contextvar.get()
    if request is None:
        return None
    raw = request.session.get("id")
    return str(raw) if raw is not None else None


def session_csrf_token() -> str | None:
    """The CSRF token of this browser's session, or ``None`` when there is no session."""
    session_id = storage_session_key()
    if session_id is None:
        return None
    return derive_csrf_token(settings.secret_key, session_id)


#: Keeps the log reference apart from every other value derived from the storage id.
_LOG_REF_INFO = b"kaleta/session-log-ref/v1"


def session_log_ref() -> str | None:
    """An opaque name for this browser's session in logs, events and problem reports.

    Not the storage id itself: that one is what the key ring files an unlock
    under, and a log line or a report is read by whoever runs the instance.
    The same browser session always gets the same reference.
    """
    session_id = storage_session_key()
    if session_id is None:
        return None
    digest = hmac.new(
        settings.secret_key.encode(), _LOG_REF_INFO + session_id.encode(), hashlib.sha256
    )
    return f"s-{digest.hexdigest()[:24]}"


#: Set once the member closes the demo instance's notice, for the rest of the session.
DEMO_BANNER_DISMISSED = "demo_banner_dismissed"


@dataclass(frozen=True)
class BrowserSession:
    """What a page needs to know about the session it runs in. None of it needs the data key."""

    member_user_id: int
    username: str
    family_id: int
    language: str
    currency: str
    dark_mode: bool
    sidebar_mini: bool
    accounts_group_by: AccountGrouping
    accounts_collapsed: list[str]
    payee_dedupe_max_distance: int
    housekeeping_duplicate_days: int
    payment_calendar_overdue_days: int
    subscriptions_detector_days: int
    transactions_page_size: LedgerPageSize
    transactions_grouping: LedgerGrouping
    transactions_upcoming_days: UpcomingDays
    week_start_mode: WeekStartMode
    default_account_id: int | None
    import_skip_duplicates_default: bool
    transfer_pairing_days: int
    transfer_amount_tolerance: Decimal
    budget_month_start_day: int
    auto_post_due_on_startup: bool
    payee_automerge_enabled: bool
    payee_automerge_threshold: float
    demo_banner: bool
    instance_admin: bool
    api_docs: bool
    locked: bool
    encryption: bool
    household_max_members: int
    csrf_token: str

    @classmethod
    def current(cls) -> BrowserSession | None:
        """The signed-in session bound to this request, or ``None``."""
        tenant = session_tenant()
        raw_user = app.storage.user.get(SESSION_USER_ID)
        csrf_token = session_csrf_token()
        if tenant is None or raw_user is None or csrf_token is None:
            return None
        ledger = LedgerPreferenceStore.read()
        auto_merge = SettingsPreferenceStore.auto_merge()
        return cls(
            member_user_id=int(raw_user),
            username=str(app.storage.user.get(SESSION_USERNAME, "")),
            family_id=tenant.tenant_id,
            language=str(app.storage.user.get("language", "en")),
            currency=_currency(app.storage.user.get("currency")),
            dark_mode=bool(app.storage.user.get("dark_mode", False)),
            sidebar_mini=bool(app.storage.user.get("sidebar_mini", False)),
            accounts_group_by=(
                "institution"
                if app.storage.user.get("accounts_group_by") == "institution"
                else "type"
            ),
            accounts_collapsed=_collapsed_groups(app.storage.user.get("accounts_collapsed")),
            payee_dedupe_max_distance=payee_max_distance(
                app.storage.user.get("payee_dedupe_max_distance")
            ),
            housekeeping_duplicate_days=duplicate_window_days(
                app.storage.user.get("housekeeping_duplicate_days")
            ),
            payment_calendar_overdue_days=overdue_window_days(
                app.storage.user.get("payment_calendar_overdue_days")
            ),
            subscriptions_detector_days=detector_window_days(
                app.storage.user.get("subscriptions_detector_days")
            ),
            transactions_page_size=ledger.transactions_page_size,
            transactions_grouping=ledger.transactions_grouping,
            transactions_upcoming_days=ledger.transactions_upcoming_days,
            week_start_mode=ledger.week_start_mode,
            default_account_id=ledger.default_account_id,
            import_skip_duplicates_default=ImportPreferences.skip_duplicates_default(
                app.storage.user.get("import_skip_duplicates_default")
            ),
            transfer_pairing_days=ImportPreferences.pairing_days(
                app.storage.user.get("transfer_pairing_days")
            ),
            transfer_amount_tolerance=ImportPreferences.amount_tolerance(
                app.storage.user.get("transfer_amount_tolerance")
            ),
            budget_month_start_day=SettingsPreferenceStore.budget_month_start_day(),
            auto_post_due_on_startup=SettingsPreferenceStore.auto_post_due_on_startup(),
            payee_automerge_enabled=auto_merge.enabled,
            payee_automerge_threshold=auto_merge.threshold,
            demo_banner=settings.demo
            and not bool(app.storage.user.get(DEMO_BANNER_DISMISSED, False)),
            instance_admin=is_instance_admin_session(),
            api_docs=settings.api_docs_enabled,
            locked=not is_unlocked(),
            encryption=settings.encryption_enabled,
            household_max_members=settings.household_max_members,
            csrf_token=csrf_token,
        )


def _currency(stored: object) -> str:
    """The currency Settings chose for this browser, or the default for anything else."""
    if isinstance(stored, str) and stored in OFFERED_CURRENCIES:
        return stored
    return DEFAULT_ACCOUNT_CURRENCY


def _collapsed_groups(stored: object) -> list[str]:
    """The folded groups of the accounts page, without what an older version kept.

    That version named a group by its label (``type:Gotówka``), so a change of the
    language or of an institution's name unfolded it.
    """
    if not isinstance(stored, list):
        return []
    return [key for key in stored if isinstance(key, str) and re.fullmatch(ACCOUNT_GROUP_KEY, key)]


def save_display_preferences(
    *,
    dark_mode: bool | None = None,
    sidebar_mini: bool | None = None,
    accounts_group_by: AccountGrouping | None = None,
    accounts_collapsed: list[str] | None = None,
    demo_banner_dismissed: bool | None = None,
) -> None:
    """Keep how this browser shows Kaleta; ``None`` leaves a preference as it is.

    The keys are the ones NiceGUI's pages read and write (``views/layout.py``),
    so both halves of the app look the same.
    """
    given = {
        "dark_mode": dark_mode,
        "sidebar_mini": sidebar_mini,
        "accounts_group_by": accounts_group_by,
        "accounts_collapsed": accounts_collapsed,
        DEMO_BANNER_DISMISSED: demo_banner_dismissed,
    }
    app.storage.user.update({key: value for key, value in given.items() if value is not None})


def session_member_ref() -> str | None:
    """``"tenant:<id>:user:<n>"`` for the signed-in member."""
    if not app.storage.user.get(SESSION_AUTHENTICATED, False):
        return None
    raw_user = app.storage.user.get(SESSION_USER_ID)
    if raw_user is None:
        return None
    tenant = session_tenant()
    if tenant is None:
        return None
    return tenant_member_ref(tenant.tenant_id, int(raw_user))


def session_data_key() -> DataKey | None:
    """The data key this session unlocked, if it did — ``None`` when locked.

    The entry must belong to the member signed in now: a storage id is
    rotated at every sign-in and the entry dropped with it, so a mismatch
    here would be a bug elsewhere, answered by refusing rather than serving.
    """
    if not settings.encryption_enabled:
        return None
    try:
        session_key = storage_session_key()
        entry = key_ring.get(session_key)
        if entry is None:
            # Another replica took the unlock: the browser's key share may
            # rebuild it here (session-key-share). Locked when it cannot.
            entry = rebuild_from_request(request_contextvar.get(), session_key)
        if entry is None or entry.member_ref != session_member_ref():
            return None
        return entry.data_key
    except (RuntimeError, KeyError, AssertionError, TypeError, ValueError):
        return None


def is_unlocked() -> bool:
    """Whether this session can read its data (always, with encryption off)."""
    return not settings.encryption_enabled or session_data_key() is not None


def stamp_admin_flags(*, instance_admin: bool, set_by_admin: bool) -> None:
    """What a sign-in learned from the registry (``kaleta.auth.admin.stamp_login_flags``)."""
    app.storage.user[SESSION_INSTANCE_ADMIN] = instance_admin
    if set_by_admin:
        app.storage.user[SESSION_SET_BY_ADMIN] = True


def is_instance_admin_session() -> bool:
    """The navigation's hint; ``/admin`` itself asks the registry."""
    return bool(app.storage.user.get(SESSION_INSTANCE_ADMIN, False))


def password_set_by_admin() -> bool:
    return bool(app.storage.user.get(SESSION_SET_BY_ADMIN, False))


def clear_password_set_by_admin() -> None:
    app.storage.user.pop(SESSION_SET_BY_ADMIN, None)


def mark_admin_step_up() -> None:
    app.storage.user[SESSION_ADMIN_STEP_UP_AT] = datetime.now(UTC).isoformat()


def admin_step_up_within(minutes: int) -> bool:
    return _within(app.storage.user.get(SESSION_ADMIN_STEP_UP_AT), minutes)


def mark_mfa_verified() -> None:
    app.storage.user[SESSION_MFA_VERIFIED_AT] = datetime.now(UTC).isoformat()


def mfa_verified_at() -> datetime | None:
    """When the second factor was last proved in this session, if ever.

    Services are handed this rather than a boolean: whether it is recent
    enough is ``MfaService``'s judgement, not the session helper's.
    """
    return _stamp(app.storage.user.get(SESSION_MFA_VERIFIED_AT))


def _stamp(raw: object) -> datetime | None:
    if raw is None:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _within(raw: object, minutes: int) -> bool:
    stamp = _stamp(raw)
    if stamp is None:
        return False
    return datetime.now(UTC) - stamp <= timedelta(minutes=minutes)


def clear_session() -> None:
    """Remove all session keys (alias for logout)."""
    logout_session()


def session_expired() -> bool:
    """True when the session outlived its absolute TTL or its idle window."""
    return session_expiry_reason() is not None


def session_expiry_reason() -> SessionExpiry | None:
    """Which limit ended the session, or ``None`` while it is still good.

    The absolute TTL is checked first: a session past both is a TTL expiry.

    The two rules treat a missing stamp differently, on purpose. A session
    with no login time is expired — the TTL rule bounds how long a stolen
    cookie stays good, and a cookie that cannot say when it was issued must
    not be trusted to be young. A session with no activity time (signed in
    before the idle timeout shipped) is treated as fresh once and stamped
    now: the idle rule only bounds an unattended screen, and a missing
    activity stamp says nothing about whether anyone is sitting at it.
    """
    if _ttl_expired():
        return "ttl"
    if _idle_expired():
        return "idle"
    return None


def _ttl_expired() -> bool:
    ttl_hours = settings.session_ttl_hours
    if ttl_hours <= 0:
        return False
    raw = app.storage.user.get(SESSION_LOGIN_AT)
    if raw is None:
        # Legacy sessions without a stamp — treat as expired so TTL applies.
        return True
    try:
        login_at = datetime.fromisoformat(str(raw))
    except ValueError:
        return True
    if login_at.tzinfo is None:
        login_at = login_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - login_at > timedelta(hours=ttl_hours)


def _idle_expired() -> bool:
    idle_hours = settings.session_idle_hours
    if idle_hours <= 0:
        return False
    now = datetime.now(UTC)
    last_seen = _stamp(app.storage.user.get(SESSION_LAST_SEEN_AT))
    if last_seen is None:
        # Pre-idle-timeout session (or an unreadable stamp): fresh on first
        # sight — see `session_expiry_reason`.
        app.storage.user[SESSION_LAST_SEEN_AT] = now.isoformat()
        return False
    return now - last_seen > timedelta(hours=idle_hours)


async def session_revoked(user_id: int, login_at: datetime | None) -> bool:
    """True when ``user_id``'s sessions were revoked after ``login_at``.

    A session that cannot say when it was issued is revoked as soon as there
    is a watermark at all — the same stance the TTL rule takes on a missing
    stamp. ``NULL`` in the database means nothing was ever revoked.
    """
    valid_from = await revocation_cache.valid_from(user_id)
    if valid_from is None:
        return False
    if login_at is None:
        return True
    return login_at < valid_from


def session_issued_at() -> datetime | None:
    """When this session last proved who it is: its sign-in, or a later revalidation."""
    stamps = [
        stamp
        for stamp in (
            _stamp(app.storage.user.get(SESSION_LOGIN_AT)),
            _stamp(app.storage.user.get(SESSION_REVALIDATED_AT)),
        )
        if stamp is not None
    ]
    return max(stamps) if stamps else None


async def current_session_revoked() -> bool:
    """``session_revoked`` for the session bound to this request."""
    raw_id = app.storage.user.get(SESSION_USER_ID)
    if raw_id is None:
        return False
    try:
        user_id = int(raw_id)
    except (TypeError, ValueError):
        return False
    return await session_revoked(user_id, session_issued_at())


def keep_session_after_revocation(user_id: int) -> None:
    """Call right after this session bumped ``user_id``'s watermark itself.

    Every other browser is out; this one, which just proved a credential to
    make the change, stays in. Also drops the cached watermark so the other
    sessions served by this process see the bump on their next page load
    rather than up to a minute later.
    """
    revocation_cache.forget(user_id)
    app.storage.user[SESSION_REVALIDATED_AT] = datetime.now(UTC).isoformat()


def user_id_from_request(request: Request) -> int | None:
    """Read authenticated user id from the NiceGUI session cookie, if present."""
    try:
        from nicegui.storage import request_contextvar

        request_contextvar.set(request)
        if not app.storage.user.get(SESSION_AUTHENTICATED, False):
            return None
        if session_expired():
            logout_session()
            return None
        raw_id = app.storage.user.get(SESSION_USER_ID)
        return int(raw_id) if raw_id is not None else None
    except (RuntimeError, KeyError, AssertionError, TypeError, ValueError):
        return None


async def authenticated_user_id(request: Request) -> int | None:
    """``user_id_from_request``, and ``None`` for a session that was revoked.

    The API's cookie path. A revoked session is refused here but not ended:
    ending it is the page guard's job, because the page guard is what tells the
    person why (``?reason=signed_out_everywhere``). A background API call that
    emptied the session first would leave that next page load nothing to
    explain. The refusal is repeated from the cached watermark, so it is cheap.
    """
    user_id = user_id_from_request(request)
    if user_id is None:
        return None
    # Before the revocation check: its watermark lives in the family's own
    # `users` table.
    ctx = session_tenant_context()
    if ctx is None:
        return None
    set_tenant(ctx)
    try:
        # `user_id_from_request` bound this request's storage, so the session
        # read here is the one the cookie names.
        if await session_revoked(user_id, session_issued_at()):
            return None
    except (RuntimeError, KeyError, AssertionError):
        # Unreadable storage is no session — the same answer, for the same
        # exceptions, that `user_id_from_request` gives.
        return None
    return user_id


def session_middleware_kwargs(cfg: Settings | None = None) -> dict[str, str | int | bool]:
    """Keyword arguments for Starlette's ``SessionMiddleware`` (via ``ui.run``).

    The cookie lives exactly as long as the app's own session TTL; with the TTL
    off (``0``) ``max_age`` is left out and Starlette's default applies.
    """
    cfg = cfg if cfg is not None else settings
    kwargs: dict[str, str | int | bool] = {
        "session_cookie": SESSION_COOKIE_NAME,
        "same_site": cfg.session_cookie_samesite,
        "https_only": cfg.session_cookie_secure,
    }
    if cfg.session_ttl_hours > 0:
        kwargs["max_age"] = cfg.session_ttl_hours * 3600
    return kwargs


def warn_secure_cookie_in_debug(cfg: Settings | None = None) -> None:
    """Say so when a debug run marks the cookie ``Secure``.

    That is the combination a developer gets by copying the hosted env file to
    a plain-http ``127.0.0.1``: the browser drops the cookie and login loops.
    """
    cfg = cfg if cfg is not None else settings
    if cfg.session_cookie_secure and cfg.debug:
        logger.warning(
            "KALETA_SESSION_COOKIE_SECURE is on in debug mode: the browser will not "
            "send the session cookie over plain http, so login only works behind TLS."
        )


def warn_insecure_cookie_in_production(cfg: Settings | None = None) -> None:
    """Say so when a production-shaped run serves the session cookie without ``Secure``.

    The opposite of :func:`warn_secure_cookie_in_debug`: with ``KALETA_DEBUG``
    off and ``session_cookie_secure`` off, the cookie is sent over plain http, so
    anyone on the network path can read it and hijack a session (assessment F-3).
    We warn rather than refuse — a plain-http production run is legitimate behind
    a TLS-terminating reverse proxy or on a trusted LAN, and the app has no
    reliable signal that TLS is in front — so the operator enables
    ``KALETA_SESSION_COOKIE_SECURE`` once it is.
    """
    cfg = cfg if cfg is not None else settings
    if not cfg.debug and not cfg.session_cookie_secure:
        logger.warning(
            "KALETA_SESSION_COOKIE_SECURE is off in a production-shaped run "
            "(KALETA_DEBUG is false): the session cookie is sent over plain http, so "
            "anyone on the network path can read it. Set KALETA_SESSION_COOKIE_SECURE=true "
            "when the instance is served over TLS (directly or behind a TLS-terminating proxy)."
        )
