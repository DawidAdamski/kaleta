# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings' two-factor card through the API, for a local and a hosted factor.

Through the real session middleware (``tests.integration.browser_sessions``): the
routes take the cookie session and its CSRF token, and refuse a bearer token.

Covers: KAL-AUTH-013, KAL-AUTH-019, KAL-AUTH-020, KAL-AUTH-045, KAL-AUTH-047
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pyotp
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from kaleta.auth import session as session_mod
from kaleta.auth.login_rate_limit import MemoryStore
from kaleta.auth.providers import (
    FactorEnrolment,
    Identity,
    MfaRequired,
    get_auth_provider,
    set_auth_provider,
)
from kaleta.auth.secret_guard import secret_guard, step_up_guard
from kaleta.crypto import key_ring
from kaleta.db import types as types_mod
from kaleta.exceptions import UnauthorizedError, ValidationError
from kaleta.services.mfa_service import RECOVERY_CODE_COUNT, TOTP_INTERVAL
from tests.household_helpers import PASSWORD
from tests.integration.browser_sessions import SAME_ORIGIN, SESSION, Browser, Family, World

MFA = "/api/v1/auth/mfa"
ENROLMENT = f"{MFA}/enrolment"
CONFIRM = f"{ENROLMENT}/confirm"
RECOVERY = f"{MFA}/recovery-codes"
DISABLE = f"{MFA}/disable"

#: Neither a current TOTP code nor a recovery code: letters a TOTP never has.
WRONG_CODE = "ZZZZZZZZZZ"


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counts of another test's families (numbered from 1 too) must not carry over."""
    monkeypatch.setattr(step_up_guard.limiter, "store", MemoryStore())
    monkeypatch.setattr(secret_guard.limiter, "store", MemoryStore())
    monkeypatch.setattr(session_mod.hosted_enrolments, "_items", {})


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


@pytest.fixture
async def phone(world: World, family: Family) -> Browser:
    """The same member in a second browser."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


async def _post(browser: Browser, url: str, body: object | None = None) -> httpx.Response:
    return await browser.http.post(url, json=body, headers=await browser.proof())


async def _status(browser: Browser) -> dict[str, Any]:
    response = await browser.http.get(MFA)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _code(secret: str) -> str:
    return pyotp.TOTP(secret, interval=TOTP_INTERVAL).now()


def _error(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


async def _turn_on(browser: Browser) -> list[str]:
    begun = await _post(browser, ENROLMENT, {})
    assert begun.status_code == 201, begun.text
    confirmed = await _post(browser, CONFIRM, {"code": _code(begun.json()["secret"])})
    assert confirmed.status_code == 200, confirmed.text
    codes: list[str] = confirmed.json()["codes"]
    return codes


# ── A local factor ───────────────────────────────────────────────────────────


async def test_setting_up_shows_the_key_once_and_a_code_turns_it_on(
    laptop: Browser, phone: Browser
) -> None:
    """Covers: KAL-AUTH-013"""
    begun = await _post(laptop, ENROLMENT, {})
    assert begun.status_code == 201, begun.text
    assert begun.headers["cache-control"] == "no-store"
    body = begun.json()
    assert body["uri"].startswith("otpauth://totp/")
    assert body["secret"] in body["uri"]
    assert body["qr_svg"].lstrip().startswith("<")
    assert (await _status(laptop))["enabled"] is False

    wrong = await _post(laptop, CONFIRM, {"code": WRONG_CODE})
    assert _error(wrong) == (422, "mfa_code_wrong")

    confirmed = await _post(laptop, CONFIRM, {"code": _code(body["secret"])})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.headers["cache-control"] == "no-store"
    codes = confirmed.json()["codes"]
    assert len(codes) == RECOVERY_CODE_COUNT == 10
    status = await _status(laptop)
    assert (status["enabled"], status["recovery_codes_remaining"]) == (True, 10)

    # Confirming is a fresh step-up, and keeps this browser in; the other is out.
    assert session_mod.SESSION_MFA_VERIFIED_AT in laptop.bucket
    assert (await laptop.http.get(SESSION)).status_code == 200
    assert (await phone.http.get(SESSION)).status_code == 401


async def test_an_abandoned_setup_is_gone(laptop: Browser) -> None:
    """Covers: KAL-AUTH-013"""
    begun = await _post(laptop, ENROLMENT, {})
    secret = begun.json()["secret"]

    dropped = await laptop.http.delete(ENROLMENT, headers=await laptop.proof())
    assert dropped.status_code == 204, dropped.text
    assert _error(await _post(laptop, CONFIRM, {"code": _code(secret)})) == (409, "conflict")
    # Nothing to drop is not an error.
    again = await laptop.http.delete(ENROLMENT, headers=await laptop.proof())
    assert again.status_code == 204


async def test_abandoning_leaves_a_confirmed_factor_alone(laptop: Browser) -> None:
    await _turn_on(laptop)
    dropped = await laptop.http.delete(ENROLMENT, headers=await laptop.proof())
    assert dropped.status_code == 204
    assert (await _status(laptop))["enabled"] is True
    assert _error(await _post(laptop, ENROLMENT, {})) == (409, "conflict")


async def test_new_recovery_codes_need_a_fresh_step_up(laptop: Browser, phone: Browser) -> None:
    """Covers: KAL-AUTH-019, KAL-AUTH-047"""
    first = await _turn_on(laptop)
    del laptop.bucket[session_mod.SESSION_MFA_VERIFIED_AT]

    refused = await _post(laptop, RECOVERY)
    assert _error(refused) == (403, "step_up_required")

    laptop.bucket[session_mod.SESSION_MFA_VERIFIED_AT] = datetime.now(UTC).isoformat()
    reissued = await _post(laptop, RECOVERY)
    assert reissued.status_code == 200, reissued.text
    assert reissued.headers["cache-control"] == "no-store"
    second = reissued.json()["codes"]
    assert len(second) == 10
    assert not set(first) & set(second)
    assert (await _status(laptop))["recovery_codes_remaining"] == 10
    assert (await laptop.http.get(SESSION)).status_code == 200


async def _second_browser(world: World, family: Family) -> Browser:
    """The same member signed in elsewhere after the factor went on (which signed out the rest)."""
    other = world.new_browser()
    await other.sign_in(family)
    assert (await other.http.get(SESSION)).status_code == 200
    return other


async def test_reissuing_signs_the_other_sessions_out(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-AUTH-019"""
    await _turn_on(laptop)
    tablet = await _second_browser(world, family)
    assert (await _post(laptop, RECOVERY)).status_code == 200
    assert (await tablet.http.get(SESSION)).status_code == 401
    assert (await laptop.http.get(SESSION)).status_code == 200


async def test_turning_off_signs_the_other_sessions_out(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-AUTH-020"""
    codes = await _turn_on(laptop)
    tablet = await _second_browser(world, family)
    turned_off = await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[0]})
    assert turned_off.status_code == 204
    assert (await tablet.http.get(SESSION)).status_code == 401
    assert (await laptop.http.get(SESSION)).status_code == 200


async def test_no_recovery_codes_without_a_factor(laptop: Browser) -> None:
    assert _error(await _post(laptop, RECOVERY)) == (422, "validation_error")


async def test_a_blank_code_is_refused_before_any_prompt_counts_it(
    laptop: Browser, family: Family
) -> None:
    await _post(laptop, ENROLMENT, {})
    blank = await _post(laptop, CONFIRM, {"code": "   "})
    assert _error(blank) == (422, "validation_error")
    key = f"tenant:{family.member.tenant_id}:user:{family.member.user_id}"
    assert _counted(step_up_guard.limiter.store, key) == (0, False)  # type: ignore[arg-type]


async def test_an_unreadable_factor_says_so(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A secret written under another KALETA_SECRET_KEY is 409 ``mfa_unreadable``, not 500."""
    codes = await _turn_on(laptop)
    monkeypatch.setattr(types_mod, "_key_source", lambda: b"a-different-key-" + b"x" * 16)
    answers = [
        _error(await _post(laptop, RECOVERY)),
        _error(await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[0]})),
    ]
    assert answers == [(409, "mfa_unreadable")] * 2


async def test_an_unreadable_setup_says_so(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _post(laptop, ENROLMENT, {})
    monkeypatch.setattr(types_mod, "_key_source", lambda: b"a-different-key-" + b"x" * 16)
    assert _error(await _post(laptop, CONFIRM, {"code": "123456"})) == (409, "mfa_unreadable")


async def test_a_locked_family_cannot_change_the_factor(laptop: Browser) -> None:
    proof = await laptop.proof()
    key_ring.lock(laptop.session_id)
    for method, url, body in WRITES:
        response = await laptop.http.request(method, url, json=body, headers=proof)
        assert _error(response) == (423, "tenant_locked"), (method, url)


class DownStore:
    """A counter store whose backend does not answer."""

    def add_failure(self, key: str, *, window_seconds: float, now: float) -> int:
        raise RedisConnectionError("down")

    def reset_failures(self, key: str) -> None:
        raise RedisConnectionError("down")

    def take_back(self, key: str) -> None:
        raise RedisConnectionError("down")

    def lock(self, key: str, *, until: float, now: float) -> None:
        raise RedisConnectionError("down")

    def locked_until(self, key: str) -> float:
        raise RedisConnectionError("down")

    def clear(self, key: str) -> None:
        raise RedisConnectionError("down")


async def test_a_counter_store_that_is_down_checks_no_secret(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-AUTH-045"""
    codes = await _turn_on(laptop)
    monkeypatch.setattr(secret_guard.limiter, "store", DownStore())
    refused = await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[0]})
    assert _error(refused) == (503, "attempts_unavailable")
    assert (await _status(laptop))["enabled"] is True


async def test_a_setup_code_is_not_checked_with_the_store_down(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-AUTH-045"""
    begun = await _post(laptop, ENROLMENT, {})
    monkeypatch.setattr(step_up_guard.limiter, "store", DownStore())
    refused = await _post(laptop, CONFIRM, {"code": _code(begun.json()["secret"])})
    assert _error(refused) == (503, "attempts_unavailable")
    assert (await _status(laptop))["enabled"] is False


async def test_turning_off_needs_the_password_and_a_code(laptop: Browser) -> None:
    """Covers: KAL-AUTH-020, KAL-AUTH-047"""
    codes = await _turn_on(laptop)

    wrong_password = await _post(laptop, DISABLE, {"password": "not it", "code": codes[0]})
    wrong_code = await _post(laptop, DISABLE, {"password": PASSWORD, "code": WRONG_CODE})
    assert _error(wrong_password) == _error(wrong_code) == (422, "mfa_disable_failed")
    assert wrong_password.json()["error"]["message"] == wrong_code.json()["error"]["message"]
    missing = await _post(laptop, DISABLE, {"password": PASSWORD})
    assert missing.status_code == 422
    assert (await _status(laptop))["enabled"] is True

    turned_off = await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[1]})
    assert turned_off.status_code == 204, turned_off.text
    assert (await _status(laptop))["enabled"] is False
    assert (await laptop.http.get(SESSION)).status_code == 200
    assert _error(await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[2]})) == (
        409,
        "conflict",
    )


async def test_turning_off_forgets_the_step_up_of_the_old_factor(laptop: Browser) -> None:
    """Covers: KAL-AUTH-047 — a stamp of the factor that went must not vouch for the next."""
    codes = await _turn_on(laptop)
    assert session_mod.SESSION_MFA_VERIFIED_AT in laptop.bucket
    turned_off = await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[0]})
    assert turned_off.status_code == 204
    assert session_mod.SESSION_MFA_VERIFIED_AT not in laptop.bucket

    await _turn_on(laptop)
    # Confirming the new factor proves it, so it stamps again on purpose.
    assert session_mod.SESSION_MFA_VERIFIED_AT in laptop.bucket


async def test_stale_answers_cost_no_try(laptop: Browser) -> None:
    """No setup to confirm and a factor already off are not wrong secrets."""
    for _ in range(6):
        assert _error(await _post(laptop, CONFIRM, {"code": WRONG_CODE})) == (409, "conflict")
        stale = await _post(laptop, DISABLE, {"password": "not it", "code": WRONG_CODE})
        assert _error(stale) == (409, "conflict")
    assert len(await _turn_on(laptop)) == 10


async def test_wrong_setup_codes_lock_the_prompt(laptop: Browser) -> None:
    """Covers: KAL-AUTH-045"""
    begun = await _post(laptop, ENROLMENT, {})
    answers = [_error(await _post(laptop, CONFIRM, {"code": WRONG_CODE})) for _ in range(5)]
    assert answers == [(422, "mfa_code_wrong")] * 4 + [(429, "too_many_attempts")]
    # Locked: even the right code is not looked at.
    right = await _post(laptop, CONFIRM, {"code": _code(begun.json()["secret"])})
    assert _error(right) == (429, "too_many_attempts")
    assert (await _status(laptop))["enabled"] is False


async def test_wrong_turn_off_tries_lock_the_prompt(laptop: Browser) -> None:
    """Covers: KAL-AUTH-020, KAL-AUTH-045"""
    codes = await _turn_on(laptop)
    answers = [
        _error(await _post(laptop, DISABLE, {"password": "not it", "code": codes[0]}))
        for _ in range(5)
    ]
    assert answers == [(422, "mfa_disable_failed")] * 4 + [(429, "too_many_attempts")]
    right = await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[1]})
    assert _error(right) == (429, "too_many_attempts")
    assert (await _status(laptop))["enabled"] is True


def _counted(guard_store: MemoryStore, key: str) -> tuple[int, bool]:
    counter = guard_store._counters.get(key)
    return (counter.failures if counter else 0), guard_store.locked_until(key) > time.time()


async def test_a_wrong_turn_off_counts_on_both_guards_to_the_lock(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-AUTH-045 — the fifth wrong try locks the password and the code prompt."""
    codes = await _turn_on(laptop)
    key = f"tenant:{family.member.tenant_id}:user:{family.member.user_id}"
    for _ in range(5):
        await _post(laptop, DISABLE, {"password": "not it", "code": codes[0]})
    assert _counted(secret_guard.limiter.store, key) == (5, True)  # type: ignore[arg-type]
    assert _counted(step_up_guard.limiter.store, key) == (5, True)  # type: ignore[arg-type]


async def test_a_locked_password_prompt_costs_the_code_prompt_nothing(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-AUTH-045 — a refusal before the secret is judged is no try."""
    codes = await _turn_on(laptop)
    key = f"tenant:{family.member.tenant_id}:user:{family.member.user_id}"
    secret_guard.limiter.store.lock(key, until=time.time() + 900, now=time.time())
    for _ in range(6):
        refused = await _post(laptop, DISABLE, {"password": PASSWORD, "code": codes[0]})
        assert _error(refused) == (429, "too_many_attempts")
    assert _counted(step_up_guard.limiter.store, key) == (0, False)  # type: ignore[arg-type]
    assert (await _status(laptop))["enabled"] is True


async def test_no_secret_reaches_the_log(laptop: Browser, caplog: pytest.LogCaptureFixture) -> None:
    codes = await _turn_on(laptop)
    caplog.set_level(logging.DEBUG)
    await _post(laptop, DISABLE, {"password": "hunter2-not-it", "code": codes[0]})
    await _post(laptop, DISABLE, {"password": PASSWORD, "code": "QQQQQQQQQQ"})
    assert "hunter2-not-it" not in caplog.text
    assert PASSWORD not in caplog.text
    assert "QQQQQQQQQQ" not in caplog.text
    assert codes[0] not in caplog.text


# ── Who may ask ──────────────────────────────────────────────────────────────

WRITES = [
    ("POST", ENROLMENT, {}),
    ("DELETE", ENROLMENT, None),
    ("POST", CONFIRM, {"code": "123456"}),
    ("POST", RECOVERY, None),
    ("POST", DISABLE, {"password": PASSWORD, "code": "123456"}),
]


@pytest.mark.parametrize(("method", "url", "body"), WRITES)
async def test_a_bearer_token_cannot_change_the_factor(
    world: World, family: Family, laptop: Browser, method: str, url: str, body: object
) -> None:
    """Covers: KAL-AUTH-047 — the family is unlocked by ``laptop``, so only the
    missing session refuses it."""
    token = await family.bearer_token()
    client = world.new_browser().http
    response = await client.request(
        method, url, json=body, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401, response.text


@pytest.mark.parametrize(("method", "url", "body"), WRITES)
async def test_a_browser_not_signed_in_cannot_change_the_factor(
    world: World, method: str, url: str, body: object
) -> None:
    """Covers: KAL-AUTH-047"""
    client = world.new_browser().http
    response = await client.request(method, url, json=body, headers=SAME_ORIGIN)
    assert response.status_code == 401, response.text


@pytest.mark.parametrize(("method", "url", "body"), WRITES)
async def test_a_write_without_the_csrf_token_is_refused(
    laptop: Browser, method: str, url: str, body: object
) -> None:
    """Covers: KAL-AUTH-047"""
    response = await laptop.http.request(method, url, json=body, headers=SAME_ORIGIN)
    assert _error(response) == (403, "csrf_failed")


async def test_one_family_does_not_see_anothers_factor(world: World, laptop: Browser) -> None:
    await _turn_on(laptop)
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    assert (await _status(neighbour))["enabled"] is False


# ── A hosted factor ──────────────────────────────────────────────────────────

RIGHT_CODE = "123456"


class FakeGoTrue:
    """One account's factors, the way GoTrue keeps them; any e-mail signs in with PASSWORD."""

    name = "supabase"

    def __init__(self) -> None:
        self.factors: dict[str, str] = {}
        self.unenrolled: list[str] = []
        self._minted = 0
        #: When set, a code check waits for it after it has verified the factor.
        self.hold: asyncio.Event | None = None
        self.checking = asyncio.Event()

    def _me(self, email: str, aal: str) -> Identity:
        claims = {"sub": "4a1c2e9b-7d3f-4b2a-9c1e-5f6a7b8c9d0e", "email": email, "aal": aal}
        payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
        return Identity(
            subject=claims["sub"],
            email=email,
            email_verified=True,
            access_token=f"eyJhbGciOiJIUzI1NiJ9.{payload}.c2ln",
        )

    async def sign_in(self, email: str, password: str) -> Identity | MfaRequired:
        if password != PASSWORD:
            msg = "Invalid e-mail or password."
            raise UnauthorizedError(msg)
        verified = [fid for fid, status in self.factors.items() if status == "verified"]
        if verified:
            return MfaRequired(identity=self._me(email, "aal1"), factor_id=verified[0])
        return self._me(email, "aal1")

    async def sign_out(self, identity: Identity) -> None:
        return None

    async def mfa_enrol(self, identity: Identity) -> FactorEnrolment:
        self._minted += 1
        factor_id = f"00000000-0000-4000-8000-{self._minted:012d}"
        self.factors[factor_id] = "unverified"
        return FactorEnrolment(
            factor_id=factor_id,
            secret="JBSWY3DPEHPK3PXP",
            uri="otpauth://totp/Kaleta:jan@example.com?secret=JBSWY3DPEHPK3PXP",
        )

    async def mfa_challenge_verify(self, identity: Identity, factor_id: str, code: str) -> Identity:
        if code != RIGHT_CODE or factor_id not in self.factors:
            msg = "That code is not right."
            raise ValidationError(msg)
        self.factors[factor_id] = "verified"
        self.checking.set()
        if self.hold is not None:
            await self.hold.wait()
        return self._me(identity.email or "", "aal2")

    async def mfa_unenrol(self, subject: str, factor_id: str) -> None:
        self.unenrolled.append(factor_id)
        self.factors.pop(factor_id, None)


@pytest.fixture
def gotrue() -> Iterator[FakeGoTrue]:
    before = get_auth_provider()
    fake = FakeGoTrue()
    set_auth_provider(fake)  # type: ignore[arg-type]
    try:
        yield fake
    finally:
        set_auth_provider(before)


async def test_a_hosted_setup_asks_for_the_password(laptop: Browser, gotrue: FakeGoTrue) -> None:
    """Covers: KAL-AUTH-013"""
    missing = await _post(laptop, ENROLMENT, {})
    assert _error(missing) == (422, "password_required")
    assert missing.json()["error"]["field"] == "password"
    wrong = await _post(laptop, ENROLMENT, {"password": "not the password"})
    assert _error(wrong) == (422, "mfa_password_wrong")
    assert gotrue.factors == {}

    begun = await _post(laptop, ENROLMENT, {"password": PASSWORD})
    assert begun.status_code == 201, begun.text
    assert begun.headers["cache-control"] == "no-store"
    assert begun.json()["secret"] == "JBSWY3DPEHPK3PXP"
    # The provider's token stays in this process: the session keeps a reference.
    assert "eyJ" not in json.dumps(dict(laptop.bucket))

    assert _error(await _post(laptop, CONFIRM, {"code": "654321"})) == (422, "mfa_code_wrong")
    confirmed = await _post(laptop, CONFIRM, {"code": RIGHT_CODE})
    assert confirmed.status_code == 200, confirmed.text
    assert len(confirmed.json()["codes"]) == 10
    assert list(gotrue.factors.values()) == ["verified"]
    assert (await _status(laptop))["enabled"] is True


async def test_wrong_hosted_passwords_lock_the_setup(laptop: Browser, gotrue: FakeGoTrue) -> None:
    """Covers: KAL-AUTH-045"""
    answers = [_error(await _post(laptop, ENROLMENT, {"password": "not it"})) for _ in range(5)]
    assert answers == [(422, "mfa_password_wrong")] * 4 + [(429, "too_many_attempts")]
    assert _error(await _post(laptop, ENROLMENT, {"password": PASSWORD})) == (
        429,
        "too_many_attempts",
    )
    assert gotrue.factors == {}


async def test_abandoning_while_a_confirm_runs_removes_nothing(
    laptop: Browser, gotrue: FakeGoTrue
) -> None:
    """Closing the dialog during the check must not unenrol the factor just verified."""
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    gotrue.hold = asyncio.Event()
    proof = await laptop.proof()
    confirm = asyncio.create_task(
        laptop.http.post(CONFIRM, json={"code": RIGHT_CODE}, headers=proof)
    )
    await gotrue.checking.wait()
    dropped = await laptop.http.delete(ENROLMENT, headers=proof)
    assert dropped.status_code == 204
    gotrue.hold.set()
    confirmed = await confirm
    assert confirmed.status_code == 200, confirmed.text
    assert gotrue.unenrolled == []
    assert list(gotrue.factors.values()) == ["verified"]
    assert (await _status(laptop))["enabled"] is True


async def test_a_wrong_hosted_code_keeps_the_setup(laptop: Browser, gotrue: FakeGoTrue) -> None:
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    assert _error(await _post(laptop, CONFIRM, {"code": "654321"})) == (422, "mfa_code_wrong")
    assert (await _post(laptop, CONFIRM, {"code": RIGHT_CODE})).status_code == 200


async def test_signing_out_drops_the_hosted_setup(
    world: World, laptop: Browser, gotrue: FakeGoTrue
) -> None:
    """A setup is the member's and the session's: not the next one's in this browser."""
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    assert session_mod.hosted_enrolments._items
    signed_out = await laptop.http.delete(SESSION, headers=await laptop.proof())
    assert signed_out.status_code == 204
    assert session_mod.hosted_enrolments._items == {}
    assert session_mod.SESSION_HOSTED_ENROLMENT_REF not in laptop.bucket

    await laptop.sign_in(world.nowakowie)
    assert _error(await _post(laptop, CONFIRM, {"code": RIGHT_CODE})) == (409, "conflict")


async def test_a_member_keeps_one_hosted_setup(
    laptop: Browser, phone: Browser, gotrue: FakeGoTrue
) -> None:
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    (first,) = gotrue.factors
    await _post(phone, ENROLMENT, {"password": PASSWORD})
    assert gotrue.unenrolled == [first]
    assert len(session_mod.hosted_enrolments._items) == 1
    assert _error(await _post(laptop, CONFIRM, {"code": RIGHT_CODE})) == (409, "conflict")
    assert (await _post(phone, CONFIRM, {"code": RIGHT_CODE})).status_code == 200


async def test_a_hosted_setup_expires(
    laptop: Browser, gotrue: FakeGoTrue, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    monkeypatch.setattr(session_mod.hosted_enrolments, "_ttl", -1)
    assert _error(await _post(laptop, CONFIRM, {"code": RIGHT_CODE})) == (409, "conflict")
    assert list(gotrue.factors.values()) == ["unverified"]


async def test_another_familys_member_cannot_use_a_hosted_setup(
    world: World, laptop: Browser, gotrue: FakeGoTrue
) -> None:
    """The same user id in another family, holding this browser's reference, gets nothing."""
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    ref = laptop.bucket[session_mod.SESSION_HOSTED_ENROLMENT_REF]
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    assert world.nowakowie.member.user_id == world.kowalscy.member.user_id
    neighbour.bucket[session_mod.SESSION_HOSTED_ENROLMENT_REF] = ref
    assert _error(await _post(neighbour, CONFIRM, {"code": RIGHT_CODE})) == (409, "conflict")
    dropped = await neighbour.http.delete(ENROLMENT, headers=await neighbour.proof())
    assert dropped.status_code == 204
    assert gotrue.unenrolled == []
    assert (await _post(laptop, CONFIRM, {"code": RIGHT_CODE})).status_code == 200


async def test_an_old_hosted_setup_goes_on_any_two_factor_request(
    laptop: Browser, phone: Browser, gotrue: FakeGoTrue, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    monkeypatch.setattr(session_mod.hosted_enrolments, "_ttl", -1)
    # Another browser's request, with no setup of its own.
    await phone.http.delete(ENROLMENT, headers=await phone.proof())
    assert session_mod.hosted_enrolments._items == {}


async def test_a_hosted_setup_belongs_to_its_browser(
    laptop: Browser, phone: Browser, gotrue: FakeGoTrue
) -> None:
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    assert _error(await _post(phone, CONFIRM, {"code": RIGHT_CODE})) == (409, "conflict")


async def test_a_hosted_setup_abandoned_is_removed_at_the_provider(
    laptop: Browser, gotrue: FakeGoTrue
) -> None:
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    (factor_id,) = gotrue.factors
    dropped = await laptop.http.delete(ENROLMENT, headers=await laptop.proof())
    assert dropped.status_code == 204
    assert gotrue.unenrolled == [factor_id]
    assert _error(await _post(laptop, CONFIRM, {"code": RIGHT_CODE})) == (409, "conflict")


async def test_a_hosted_factor_turns_off_with_password_and_code(
    laptop: Browser, gotrue: FakeGoTrue
) -> None:
    """Covers: KAL-AUTH-020"""
    await _post(laptop, ENROLMENT, {"password": PASSWORD})
    await _post(laptop, CONFIRM, {"code": RIGHT_CODE})

    wrong_password = await _post(laptop, DISABLE, {"password": "nope-nope", "code": RIGHT_CODE})
    wrong_code = await _post(laptop, DISABLE, {"password": PASSWORD, "code": "654321"})
    assert _error(wrong_password) == _error(wrong_code) == (422, "mfa_disable_failed")

    turned_off = await _post(laptop, DISABLE, {"password": PASSWORD, "code": RIGHT_CODE})
    assert turned_off.status_code == 204, turned_off.text
    assert gotrue.factors == {}
    assert (await _status(laptop))["enabled"] is False
