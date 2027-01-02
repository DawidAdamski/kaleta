# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Security over the API: the data passphrase, sessions and API tokens.

Real browser sessions against the real API (``tests.integration.browser_sessions``),
two families, encryption on. Every route is the browser session's alone: a bearer
token, a request with no session and a write without the CSRF token are refused.

Covers: KAL-ENC-006, KAL-ENC-007, KAL-ENC-017, KAL-AUTH-017, KAL-AUTH-029, KAL-AUTH-045,
KAL-AUTH-048, KAL-AUTH-049
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import httpx
import pyotp
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from kaleta.auth import session as session_mod
from kaleta.auth.login_rate_limit import MemoryStore
from kaleta.auth.secret_guard import secret_guard
from kaleta.auth.session_security import passphrase_change_quota
from kaleta.config import settings
from kaleta.crypto import key_ring
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.exceptions import ConflictError, ValidationError
from kaleta.models.api_token import ApiToken
from kaleta.models.user import User
from kaleta.services import local_identity_service
from kaleta.services.api_token_service import ApiTokenService
from kaleta.services.key_service import KeyService
from kaleta.services.mfa_service import TOTP_INTERVAL, MfaService
from tests.household_helpers import PASSWORD, key_service_call
from tests.integration.browser_sessions import (
    ACCOUNTS,
    BASE_URL,
    SAME_ORIGIN,
    SESSION,
    Browser,
    Family,
    World,
)

KEYS = f"{SESSION}/keys"
PASSPHRASE = f"{SESSION}/passphrase"
RECOVERY_CODE = f"{SESSION}/recovery-code"
EVERYWHERE = f"{SESSION}/sign-out-everywhere"
LOCK = f"{SESSION}/lock"
TOKENS = "/api/v1/auth/tokens"
NEW_PASSPHRASE = "a brand new data passphrase"


def _passphrase_of(family: Family) -> str:
    return f"the passphrase of {family.member.email}"


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counts of another test's families (numbered from 1 too) must not carry over."""
    monkeypatch.setattr(secret_guard.limiter, "store", MemoryStore())
    monkeypatch.setattr(passphrase_change_quota, "store", MemoryStore())


class DownStore(MemoryStore):
    """A counter store whose backend does not answer."""

    def add_failure(self, key: str, *, window_seconds: float, now: float) -> int:
        raise RedisConnectionError("down")


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    browser = world.new_browser()
    await browser.sign_in(family)
    return browser


@pytest.fixture
async def guarded_laptop(world: World, family: Family) -> Browser:
    """Signed in and unlocked after the member turned two-factor on (which ends sessions)."""
    await _turn_on_two_factor(family)
    browser = world.new_browser()
    await browser.sign_in(family)
    return browser


async def _opens(family: Family, passphrase: str) -> bool:
    async def _open(service: KeyService) -> bool:
        try:
            await service.open(passphrase)
        except ValidationError:
            return False
        return True

    return bool(await key_service_call(family.member, _open))


async def _turn_on_two_factor(family: Family) -> None:
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            mfa = MfaService(session)
            enrolment = await mfa.begin_enrolment(family.member.user_id)
            code = pyotp.TOTP(enrolment.secret, interval=TOTP_INTERVAL).at(int(time.time()))
            await mfa.confirm_enrolment(family.member.user_id, str(code))


def _stamp_step_up(browser: Browser, *, minutes_ago: float = 0) -> None:
    stamp = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    browser.bucket[session_mod.SESSION_MFA_VERIFIED_AT] = stamp.isoformat()


async def _tokens_in(family: Family) -> list[tuple[str, bool]]:
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            tokens = await ApiTokenService(session).list_tokens(user_id=family.member.user_id)
    return [(token.label, token.is_active) for token in tokens]


def _script(world: World) -> httpx.AsyncClient:
    """A client with no cookie jar of its own to speak of: a script with a token."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=world.app), base_url=BASE_URL)


def _error(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, str(response.json()["error"]["code"])


# ── GET /session/keys ───────────────────────────────────────────────────────


async def test_keys_say_encryption_is_on_and_a_recovery_code_exists(laptop: Browser) -> None:
    """Covers: KAL-ENC-006"""
    response = await laptop.http.get(KEYS)

    assert response.status_code == 200
    assert response.json() == {"encryption": True, "has_recovery": True}


# ── POST /session/passphrase ─────────────────────────────────────────────────


async def test_changing_the_passphrase_makes_the_new_one_open_the_key(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-ENC-006"""
    response = await laptop.http.post(
        PASSPHRASE,
        json={"current_passphrase": _passphrase_of(family), "new_passphrase": NEW_PASSPHRASE},
        headers=await laptop.proof(),
    )

    assert response.status_code == 204, response.text
    assert await _opens(family, NEW_PASSPHRASE)
    assert not await _opens(family, _passphrase_of(family))


async def test_a_wrong_current_passphrase_has_its_own_code(laptop: Browser, family: Family) -> None:
    """Covers: KAL-ENC-006"""
    response = await laptop.http.post(
        PASSPHRASE,
        json={"current_passphrase": "not the passphrase", "new_passphrase": NEW_PASSPHRASE},
        headers=await laptop.proof(),
    )

    assert _error(response) == (422, "wrong_passphrase")
    assert response.json()["error"]["field"] == "current_passphrase"
    assert "not the passphrase" not in response.text
    assert await _opens(family, _passphrase_of(family))


@pytest.mark.parametrize(
    ("new", "code"),
    [("too short", "passphrase_too_short"), (PASSWORD, "passphrase_is_login_password")],
)
async def test_a_refused_new_passphrase_has_its_own_code(
    laptop: Browser, family: Family, new: str, code: str
) -> None:
    """Covers: KAL-ENC-006"""
    response = await laptop.http.post(
        PASSPHRASE,
        json={"current_passphrase": _passphrase_of(family), "new_passphrase": new},
        headers=await laptop.proof(),
    )

    assert _error(response) == (422, code)
    assert response.json()["error"]["field"] == "new_passphrase"
    assert await _opens(family, _passphrase_of(family))


async def test_the_login_password_is_not_checked_before_the_current_passphrase(
    laptop: Browser, family: Family
) -> None:
    """A session that does not know the passphrase learns nothing about the password.

    Covers: KAL-ENC-006
    """
    response = await laptop.http.post(
        PASSPHRASE,
        json={"current_passphrase": "not the passphrase", "new_passphrase": PASSWORD},
        headers=await laptop.proof(),
    )

    assert _error(response) == (422, "wrong_passphrase")


async def test_five_wrong_passphrases_lock_the_change_for_this_member_only(
    world: World, laptop: Browser, family: Family
) -> None:
    """Covers: KAL-ENC-006, KAL-AUTH-045"""
    proof = await laptop.proof()
    wrong = {"current_passphrase": "not the passphrase", "new_passphrase": NEW_PASSPHRASE}
    answers = [
        _error(await laptop.http.post(PASSPHRASE, json=wrong, headers=proof)) for _ in range(5)
    ]
    assert answers == [(422, "wrong_passphrase")] * 4 + [(429, "too_many_attempts")]

    # Locked: checked before the passphrase is, so the right one is refused too.
    right = {"current_passphrase": _passphrase_of(family), "new_passphrase": NEW_PASSPHRASE}
    assert _error(await laptop.http.post(PASSPHRASE, json=right, headers=proof)) == (
        429,
        "too_many_attempts",
    )
    assert await _opens(family, _passphrase_of(family))

    # The same user id in the other family has a count of its own.
    other = world.new_browser()
    await other.sign_in(world.nowakowie)
    theirs = {
        "current_passphrase": _passphrase_of(world.nowakowie),
        "new_passphrase": NEW_PASSPHRASE,
    }
    response = await other.http.post(PASSPHRASE, json=theirs, headers=await other.proof())
    assert response.status_code == 204, response.text


async def test_a_too_short_new_passphrase_costs_no_try(laptop: Browser, family: Family) -> None:
    """Covers: KAL-ENC-006, KAL-AUTH-045"""
    proof = await laptop.proof()
    short = {"current_passphrase": "not the passphrase", "new_passphrase": "too short"}
    for _ in range(6):
        assert _error(await laptop.http.post(PASSPHRASE, json=short, headers=proof)) == (
            422,
            "passphrase_too_short",
        )
    right = {"current_passphrase": _passphrase_of(family), "new_passphrase": NEW_PASSPHRASE}
    assert (await laptop.http.post(PASSPHRASE, json=right, headers=proof)).status_code == 204


# ── POST /session/recovery-code ──────────────────────────────────────────────


async def test_a_new_recovery_code_is_shown_once_and_not_cached(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-ENC-017"""
    response = await laptop.http.post(
        RECOVERY_CODE, json={"passphrase": _passphrase_of(family)}, headers=await laptop.proof()
    )

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    code = response.json()["recovery_code"]

    async def _recover(service: KeyService) -> str:
        return await service.recover("a-recovering-browser", code, NEW_PASSPHRASE)

    assert await key_service_call(family.member, _recover)
    assert await _opens(family, NEW_PASSPHRASE)


async def test_a_new_recovery_code_needs_the_passphrase(laptop: Browser) -> None:
    """Covers: KAL-ENC-017"""
    response = await laptop.http.post(
        RECOVERY_CODE, json={"passphrase": "not the passphrase"}, headers=await laptop.proof()
    )

    assert _error(response) == (422, "wrong_passphrase")
    assert "recovery_code" not in response.text


async def test_five_wrong_passphrases_lock_the_recovery_code(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-ENC-017, KAL-AUTH-045"""
    proof = await laptop.proof()
    answers = [
        _error(
            await laptop.http.post(
                RECOVERY_CODE, json={"passphrase": "not the passphrase"}, headers=proof
            )
        )
        for _ in range(5)
    ]
    assert answers == [(422, "wrong_passphrase")] * 4 + [(429, "too_many_attempts")]

    response = await laptop.http.post(
        RECOVERY_CODE, json={"passphrase": _passphrase_of(family)}, headers=proof
    )
    assert _error(response) == (429, "too_many_attempts")
    assert "recovery_code" not in response.text


# ── POST /session/lock ───────────────────────────────────────────────────────


async def test_locking_now_keeps_the_session_and_locks_the_api(laptop: Browser) -> None:
    """Covers: KAL-ENC-007"""
    response = await laptop.http.post(LOCK, headers=await laptop.proof())

    assert response.status_code == 204, response.text
    assert _error(await laptop.http.get(ACCOUNTS)) == (423, "tenant_locked")
    session = await laptop.http.get(SESSION)
    assert (session.status_code, session.json()["locked"]) == (200, True)
    assert (await laptop.http.post(LOCK, headers=await laptop.proof())).status_code == 204


# ── POST /session/sign-out-everywhere ────────────────────────────────────────


async def test_signing_out_everywhere_ends_every_session_and_every_unlock(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-AUTH-029"""
    phone = world.new_browser()
    await phone.sign_in(family)
    member_ref = f"tenant:{family.member.tenant_id}:user:{family.member.user_id}"

    response = await laptop.http.post(EVERYWHERE, headers=await laptop.proof())

    assert response.status_code == 204, response.text
    assert (await laptop.http.get(SESSION)).status_code == 401
    assert (await phone.http.get(SESSION)).status_code == 401
    assert key_ring.for_member(member_ref) is None


async def test_signing_out_everywhere_needs_a_fresh_step_up(
    world: World, family: Family, guarded_laptop: Browser
) -> None:
    """Covers: KAL-AUTH-029"""
    laptop = guarded_laptop
    phone = world.new_browser()
    await phone.sign_in(family)

    _stamp_step_up(laptop, minutes_ago=30)
    refused = await laptop.http.post(EVERYWHERE, headers=await laptop.proof())
    assert _error(refused) == (403, "step_up_required")
    assert (await phone.http.get(SESSION)).status_code == 200

    _stamp_step_up(laptop)
    response = await laptop.http.post(EVERYWHERE, headers=await laptop.proof())
    assert response.status_code == 204, response.text
    assert (await phone.http.get(SESSION)).status_code == 401


# ── /auth/tokens ─────────────────────────────────────────────────────────────


async def test_a_created_token_is_shown_once_listed_without_it_and_works(
    world: World, laptop: Browser, family: Family
) -> None:
    """Covers: KAL-AUTH-049"""
    created = await laptop.http.post(
        TOKENS, json={"label": "  backup  script "}, headers=await laptop.proof()
    )

    assert created.status_code == 201, created.text
    assert created.headers["cache-control"] == "no-store"
    body = created.json()
    assert body["label"] == "backup script"
    assert body["token"].startswith(f"kt_{family.member.tenant_id}_")

    listed = (await laptop.http.get(TOKENS)).json()
    assert [(row["label"], row["is_active"]) for row in listed] == [("backup script", True)]
    assert "token" not in listed[0]

    async with _script(world) as script:
        used = await script.get(ACCOUNTS, headers={"Authorization": f"Bearer {body['token']}"})
    assert used.status_code == 200


async def test_a_revoked_token_stops_working(world: World, laptop: Browser, family: Family) -> None:
    """Covers: KAL-AUTH-049"""
    raw = await family.bearer_token()
    token_id = (await laptop.http.get(TOKENS)).json()[0]["id"]

    response = await laptop.http.delete(f"{TOKENS}/{token_id}", headers=await laptop.proof())

    assert response.status_code == 204, response.text
    assert await _tokens_in(family) == [("script", False)]
    async with _script(world) as script:
        used = await script.get(ACCOUNTS, headers={"Authorization": f"Bearer {raw}"})
    assert used.status_code == 401


async def test_another_familys_token_is_not_found(world: World, laptop: Browser) -> None:
    """Their token has id 1 in their schema; this family has no token 1.

    Covers: KAL-AUTH-049
    """
    await world.nowakowie.bearer_token()

    response = await laptop.http.delete(f"{TOKENS}/1", headers=await laptop.proof())

    assert _error(response) == (404, "not_found")
    assert await _tokens_in(world.nowakowie) == [("script", True)]


async def test_tokens_need_a_fresh_step_up_with_two_factor_on(
    guarded_laptop: Browser, family: Family
) -> None:
    """Covers: KAL-AUTH-017"""
    laptop = guarded_laptop
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            await ApiTokenService(session).create_token(
                user_id=family.member.user_id, label="script", mfa_verified_at=datetime.now(UTC)
            )
    proof = await laptop.proof()

    created = await laptop.http.post(TOKENS, json={"label": "ci"}, headers=proof)
    revoked = await laptop.http.delete(f"{TOKENS}/1", headers=proof)

    assert _error(created) == (403, "step_up_required")
    assert _error(revoked) == (403, "step_up_required")
    assert await _tokens_in(family) == [("script", True)]

    _stamp_step_up(laptop)
    assert (await laptop.http.post(TOKENS, json={"label": "ci"}, headers=proof)).status_code == 201


# ── Who may ask ──────────────────────────────────────────────────────────────

_WRITES = [
    ("POST", PASSPHRASE, {"current_passphrase": "x" * 12, "new_passphrase": NEW_PASSPHRASE}),
    ("POST", RECOVERY_CODE, {"passphrase": "x" * 12}),
    ("POST", EVERYWHERE, None),
    ("POST", LOCK, None),
    ("POST", TOKENS, {"label": "ci"}),
    ("DELETE", f"{TOKENS}/1", None),
]
_READS = [("GET", KEYS, None), ("GET", TOKENS, None)]


@pytest.mark.parametrize(("method", "url", "body"), _WRITES + _READS)
async def test_a_bearer_token_is_refused(
    world: World, laptop: Browser, family: Family, method: str, url: str, body: object
) -> None:
    """Covers: KAL-AUTH-048"""
    raw = await family.bearer_token()
    async with _script(world) as script:
        response = await script.request(
            method, url, json=body, headers={"Authorization": f"Bearer {raw}"}
        )

    assert response.status_code == 401
    assert await _tokens_in(family) == [("script", True)]
    assert await _opens(family, _passphrase_of(family))
    # The browser beside the script is still signed in and unlocked.
    session = await laptop.http.get(SESSION)
    assert (session.status_code, session.json()["locked"]) == (200, False)


@pytest.mark.parametrize(("method", "url", "body"), _WRITES + _READS)
async def test_no_session_is_refused(world: World, method: str, url: str, body: object) -> None:
    """Covers: KAL-AUTH-048"""
    stranger = world.new_browser()

    response = await stranger.http.request(method, url, json=body, headers=SAME_ORIGIN)

    assert response.status_code == 401


@pytest.mark.parametrize(("method", "url", "body"), _WRITES)
async def test_a_write_without_the_csrf_token_is_refused(
    laptop: Browser, family: Family, method: str, url: str, body: object
) -> None:
    """Covers: KAL-AUTH-048"""
    await family.bearer_token()

    response = await laptop.http.request(method, url, json=body, headers=SAME_ORIGIN)

    assert _error(response) == (403, "csrf_failed")
    assert await _tokens_in(family) == [("script", True)]
    assert (await laptop.http.get(SESSION)).status_code == 200


# ── Limits beyond the guard ─────────────────────────────────────────────────


def _change(current: str, new: str) -> dict[str, str]:
    return {"current_passphrase": current, "new_passphrase": new}


async def test_three_checked_changes_an_hour_successes_included(
    laptop: Browser, family: Family
) -> None:
    """A right passphrase clears the guard; the quota keeps a guesser of the login
    password to three tries an hour.

    Covers: KAL-ENC-006
    """
    proof = await laptop.proof()
    first, second = _passphrase_of(family), NEW_PASSPHRASE
    answers = [
        _error(await laptop.http.post(PASSPHRASE, json=_change(first, PASSWORD), headers=proof)),
        (
            await laptop.http.post(PASSPHRASE, json=_change(first, second), headers=proof)
        ).status_code,
        _error(await laptop.http.post(PASSPHRASE, json=_change(second, PASSWORD), headers=proof)),
    ]
    assert answers == [
        (422, "passphrase_is_login_password"),
        204,
        (422, "passphrase_is_login_password"),
    ]

    refused = await laptop.http.post(PASSPHRASE, json=_change(second, first), headers=proof)
    assert _error(refused) == (429, "too_many_attempts")
    assert await _opens(family, second)


async def test_a_change_quota_that_cannot_be_counted_checks_nothing(
    laptop: Browser, family: Family, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-ENC-006"""
    monkeypatch.setattr(passphrase_change_quota, "store", DownStore())
    response = await laptop.http.post(
        PASSPHRASE,
        json=_change(_passphrase_of(family), NEW_PASSPHRASE),
        headers=await laptop.proof(),
    )
    assert _error(response) == (503, "attempts_unavailable")
    assert await _opens(family, _passphrase_of(family))


async def test_a_reused_login_password_costs_a_try(laptop: Browser, family: Family) -> None:
    """Covers: KAL-ENC-006, KAL-AUTH-045"""
    proof = await laptop.proof()
    reused = await laptop.http.post(
        PASSPHRASE, json=_change(_passphrase_of(family), PASSWORD), headers=proof
    )
    assert _error(reused) == (422, "passphrase_is_login_password")
    wrong = _change("not the passphrase", NEW_PASSPHRASE)
    answers = [
        _error(await laptop.http.post(PASSPHRASE, json=wrong, headers=proof)) for _ in range(4)
    ]
    assert answers == [(422, "wrong_passphrase")] * 3 + [(429, "too_many_attempts")]


async def test_an_error_that_checked_no_secret_gives_the_try_back(
    laptop: Browser, family: Family, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-AUTH-045"""

    async def _rekeying(*_args: object, **_kwargs: object) -> None:
        raise ConflictError("Your household is being re-keyed.", message_key="errors.key.rekeying")

    proof = await laptop.proof()
    with monkeypatch.context() as patched:
        patched.setattr(KeyService, "change_passphrase", _rekeying)
        answers = [
            _error(
                await laptop.http.post(
                    PASSPHRASE, json=_change("not checked at all", NEW_PASSPHRASE), headers=proof
                )
            )
            for _ in range(6)
        ]
    assert answers == [(409, "conflict")] * 6
    response = await laptop.http.post(
        PASSPHRASE, json=_change(_passphrase_of(family), NEW_PASSPHRASE), headers=proof
    )
    assert response.status_code == 204, response.text


async def test_the_login_password_is_checked_off_the_event_loop(
    laptop: Browser, family: Family, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Argon2 at 64 MiB would stall every other request of the one event loop.

    Covers: KAL-ENC-006
    """
    real_to_thread = local_identity_service.asyncio.to_thread
    seen: list[str] = []

    async def _spy(func: object, /, *args: object, **kwargs: object) -> object:
        seen.append(getattr(func, "__name__", repr(func)))
        return await real_to_thread(func, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(local_identity_service.asyncio, "to_thread", _spy)
    response = await laptop.http.post(
        PASSPHRASE, json=_change(_passphrase_of(family), PASSWORD), headers=await laptop.proof()
    )
    assert _error(response) == (422, "passphrase_is_login_password")
    assert "_matches" in seen


# ── Encryption off, a locked family ──────────────────────────────────────────


async def test_with_encryption_off_there_is_no_passphrase_to_change(
    laptop: Browser, family: Family, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-ENC-006, KAL-ENC-017"""
    monkeypatch.setattr(settings, "encryption", "off")
    proof = await laptop.proof()

    keys = await laptop.http.get(KEYS)
    changed = await laptop.http.post(
        PASSPHRASE, json=_change(_passphrase_of(family), NEW_PASSPHRASE), headers=proof
    )
    code = await laptop.http.post(
        RECOVERY_CODE, json={"passphrase": _passphrase_of(family)}, headers=proof
    )

    assert keys.json() == {"encryption": False, "has_recovery": False}
    assert _error(changed) == (404, "not_found")
    assert _error(code) == (404, "not_found")
    assert await _opens(family, _passphrase_of(family))


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        ("POST", PASSPHRASE, {"current_passphrase": "x" * 12, "new_passphrase": NEW_PASSPHRASE}),
        ("POST", RECOVERY_CODE, {"passphrase": "x" * 12}),
        ("POST", EVERYWHERE, None),
        ("POST", TOKENS, {"label": "ci"}),
        ("DELETE", f"{TOKENS}/1", None),
    ],
)
async def test_a_locked_family_is_refused_with_423(
    world: World, laptop: Browser, family: Family, method: str, url: str, body: object
) -> None:
    """Covers: KAL-ENC-007"""
    await family.bearer_token()
    proof = await laptop.proof()
    assert (await laptop.http.post(LOCK, headers=proof)).status_code == 204
    phone = world.new_browser()
    await phone.sign_in(family)

    response = await laptop.http.request(method, url, json=body, headers=proof)

    assert _error(response) == (423, "tenant_locked")
    assert await _tokens_in(family) == [("script", True)]
    assert (await phone.http.get(SESSION)).status_code == 200


# ── Token input ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "label",
    ["", "   ", "x" * 101, "nul\x00byte", "bell\x07"],
    ids=["empty", "blank", "long", "nul", "bell"],
)
async def test_a_label_the_table_cannot_hold_is_refused(
    laptop: Browser, family: Family, label: str
) -> None:
    """Covers: KAL-AUTH-049"""
    response = await laptop.http.post(TOKENS, json={"label": label}, headers=await laptop.proof())

    assert _error(response) == (422, "validation_error")
    assert response.json()["error"]["field"] == "label"
    assert await _tokens_in(family) == []


async def test_a_token_id_beyond_the_column_is_refused(laptop: Browser) -> None:
    """Covers: KAL-AUTH-049"""
    proof = await laptop.proof()
    too_big = await laptop.http.delete(f"{TOKENS}/{2**31}", headers=proof)
    zero = await laptop.http.delete(f"{TOKENS}/0", headers=proof)

    assert _error(too_big) == (422, "validation_error")
    assert _error(zero) == (422, "validation_error")


async def test_another_members_token_is_neither_listed_nor_revoked(
    laptop: Browser, family: Family
) -> None:
    """The same family, another member: the token is theirs alone.

    Covers: KAL-AUTH-049
    """
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            ania = User(username="ania@example.com", email="ania@example.com")
            session.add(ania)
            await session.flush()
            theirs = ApiToken(token_hash="f" * 64, label="ania's script", user_id=ania.id)
            session.add(theirs)
            await session.commit()
            token_id = theirs.id

    listed = await laptop.http.get(TOKENS)
    revoked = await laptop.http.delete(f"{TOKENS}/{token_id}", headers=await laptop.proof())

    assert listed.json() == []
    assert _error(revoked) == (404, "not_found")
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            row = await session.get(ApiToken, token_id)
            assert row is not None and row.revoked_at is None
