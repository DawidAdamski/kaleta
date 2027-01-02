# SPDX-License-Identifier: AGPL-3.0-or-later
"""Step-up over the API, and the attempt guard every secret prompt goes through.

Through the real session middleware (``tests.integration.browser_sessions``): two
families whose members both have user id 1, so a count keyed by the user id alone
would be shared between them.

Covers: KAL-AUTH-045, KAL-AUTH-046
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import fakeredis
import pyotp
import pytest
from fastapi import Depends
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import ReadOnlyError

from kaleta.api.deps import require_fresh_step_up
from kaleta.auth import session as session_mod
from kaleta.auth.login_rate_limit import LoginRateLimiter, MemoryStore, RedisStore
from kaleta.auth.providers import Identity, MfaRequired, set_auth_provider
from kaleta.auth.secret_guard import SecretGuard, secret_guard, step_up_guard
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.exceptions import (
    AttemptCounterUnavailableError,
    EncryptionError,
    ExternalServiceError,
    TooManyAttemptsError,
    UnauthorizedError,
    ValidationError,
)
from kaleta.models.user_mfa import MFA_KIND_SUPABASE, UserMfa
from kaleta.services.mfa_service import TOTP_INTERVAL, MfaService
from tests.integration.browser_sessions import SAME_ORIGIN, Browser, Family, World

STEP_UP = "/api/v1/session/step-up"
MFA = "/api/v1/auth/mfa"
GUARDED = "/test/needs-step-up"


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


class ReadOnlyStore(MemoryStore):
    """A store that answers reads and refuses every write (a Redis replica, say)."""

    def add_failure(self, key: str, *, window_seconds: float, now: float) -> int:
        raise ReadOnlyError("read only")

    def lock(self, key: str, *, until: float, now: float) -> None:
        raise ReadOnlyError("read only")

    def take_back(self, key: str) -> None:
        raise ReadOnlyError("read only")

    def clear(self, key: str) -> None:
        raise ReadOnlyError("read only")


HOSTED_PASSWORD = "the login password"
HOSTED_CODE = "246810"


class FakeProvider:
    """The hosted identity provider, as far as the step-up asks it."""

    name = "supabase"

    def __init__(self) -> None:
        self.sign_ins: list[str] = []
        #: The provider answers 5xx (or its own 429) to everything.
        self.down = False

    async def sign_in(self, email: str, password: str) -> Identity | MfaRequired:
        self.sign_ins.append(email)
        if self.down:
            raise ExternalServiceError("The sign-in service is not answering properly.")
        if password != HOSTED_PASSWORD:
            raise UnauthorizedError("Invalid e-mail or password.")
        me = Identity(subject="sub-1", email=email, email_verified=True, access_token="t")
        return MfaRequired(identity=me, factor_id="factor-1")

    async def mfa_challenge_verify(self, identity: Identity, factor_id: str, code: str) -> Identity:
        if code != HOSTED_CODE:
            raise ValidationError("That code is not right.")
        return identity

    async def sign_out(self, identity: Identity) -> None:
        return None


@pytest.fixture
def hosted() -> Iterator[FakeProvider]:
    provider = FakeProvider()
    set_auth_provider(provider)  # type: ignore[arg-type]
    yield provider
    set_auth_provider(None)


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counts of another test's families (numbered from 1 too) must not carry over."""
    monkeypatch.setattr(step_up_guard.limiter, "store", MemoryStore())
    monkeypatch.setattr(secret_guard.limiter, "store", MemoryStore())


@pytest.fixture
def guarded(world: World) -> None:
    """A route that needs a fresh step-up, as sign-out-everywhere will: the shared dependency."""

    async def needs_step_up(_user_id: int = Depends(require_fresh_step_up)) -> dict[str, bool]:
        return {"done": True}

    world.app.post(GUARDED)(needs_step_up)


async def _enrol(family: Family) -> str:
    """Turn two-factor authentication on for the family's member; the TOTP secret."""
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            mfa = MfaService(session)
            enrolment = await mfa.begin_enrolment(family.member.user_id)
            await mfa.confirm_enrolment(family.member.user_id, _code_at(enrolment.secret, 0))
    return enrolment.secret


async def _turn_off(family: Family) -> None:
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            await MfaService(session).disable_for_admin(family.member.user_id)


def _code_at(secret: str, steps: int) -> str:
    """The code ``steps`` periods from now: each one is accepted once."""
    moment = int(time.time()) + steps * TOTP_INTERVAL
    return str(pyotp.TOTP(secret, interval=TOTP_INTERVAL).at(moment))


async def _signed_in(world: World, family: Family) -> Browser:
    browser = world.new_browser()
    await browser.sign_in(family)
    return browser


async def _step_up(browser: Browser, code: str) -> tuple[int, str | None, dict[str, str]]:
    response = await browser.http.post(STEP_UP, json={"code": code}, headers=await browser.proof())
    error = response.json()["error"] if response.content else None
    return response.status_code, (error or {}).get("code"), dict(response.headers)


async def _status(browser: Browser) -> dict[str, object]:
    response = await browser.http.get(MFA)
    assert response.status_code == 200, response.text
    return dict(response.json())


class TestStepUp:
    async def test_a_right_code_is_fresh_for_the_session(self, world: World) -> None:
        """Covers: KAL-AUTH-046"""
        secret = await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        before = await _status(laptop)
        assert (before["step_up_due"], before["factor"], before["reenrolment_required"]) == (
            True,
            "local",
            False,
        )

        status, code, _ = await _step_up(laptop, "000000")
        assert (status, code) == (422, "step_up_failed")
        status, _code, _ = await _step_up(laptop, _code_at(secret, 1))
        assert status == 204

        assert (await _status(laptop))["step_up_due"] is False
        stamp = laptop.bucket[session_mod.SESSION_MFA_VERIFIED_AT]
        assert datetime.now(UTC) - datetime.fromisoformat(stamp) < timedelta(minutes=1)

    async def test_a_wrong_code_answers_at_its_field(self, world: World) -> None:
        """Covers: KAL-AUTH-046"""
        await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        response = await laptop.http.post(
            STEP_UP, json={"code": "123456"}, headers=await laptop.proof()
        )
        assert response.status_code == 422
        error = response.json()["error"]
        assert (error["code"], error["field"], error["message_key"]) == (
            "step_up_failed",
            "code",
            "errors.session.step_up_failed",
        )
        # The code is never repeated back.
        assert "123456" not in response.text

    async def test_a_factor_turned_off_meanwhile_costs_no_try(self, world: World) -> None:
        """Covers: KAL-AUTH-046"""
        laptop = await _signed_in(world, world.kowalscy)
        assert (await _status(laptop))["step_up_due"] is False
        for _ in range(6):
            status, code, _ = await _step_up(laptop, "000000")
            assert (status, code) == (409, "mfa_off")

        secret = await _enrol(world.kowalscy)
        status, _code, _ = await _step_up(laptop, _code_at(secret, 1))
        assert status == 204
        await _turn_off(world.kowalscy)
        status, code, _ = await _step_up(laptop, "000000")
        assert (status, code) == (409, "mfa_off")

    async def test_a_recovery_code_stands_in_for_the_app(self, world: World) -> None:
        """Covers: KAL-AUTH-046"""
        family = world.kowalscy
        with use_tenant(family.member.context(family.key)), use_data_key(family.key):
            async with AsyncSessionFactory() as session:
                mfa = MfaService(session)
                user_id = family.member.user_id
                enrolment = await mfa.begin_enrolment(user_id)
                codes = await mfa.confirm_enrolment(user_id, _code_at(enrolment.secret, 0))
        laptop = await _signed_in(world, world.kowalscy)
        status, _code, _ = await _step_up(laptop, codes[0])
        assert status == 204
        laptop.bucket.pop(session_mod.SESSION_MFA_VERIFIED_AT)
        status, code, _ = await _step_up(laptop, codes[0])
        assert (status, code) == (422, "step_up_failed")

    async def test_only_a_browser_session_with_its_proof_may_step_up(self, world: World) -> None:
        """Covers: KAL-AUTH-046"""
        # Minted while the factor is off: with it on, minting needs a step-up itself.
        token = await world.kowalscy.bearer_token()
        secret = await _enrol(world.kowalscy)
        nobody = world.new_browser()
        response = await nobody.http.post(
            STEP_UP, json={"code": _code_at(secret, 1)}, headers=SAME_ORIGIN
        )
        assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")

        script = world.new_browser()
        response = await script.http.post(
            STEP_UP,
            json={"code": _code_at(secret, 1)},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 401

        laptop = await _signed_in(world, world.kowalscy)
        # A token can read the status (riding on the laptop's unlock); it has no
        # session a code could be fresh in.
        read = await script.http.get(MFA, headers={"Authorization": f"Bearer {token}"})
        assert read.json()["step_up_due"] is True, read.text
        response = await laptop.http.post(
            STEP_UP, json={"code": _code_at(secret, 1)}, headers=SAME_ORIGIN
        )
        assert (response.status_code, response.json()["error"]["code"]) == (403, "csrf_failed")
        assert (await _status(laptop))["step_up_due"] is True

    async def test_a_guarded_action_needs_a_fresh_step_up(
        self, world: World, guarded: None
    ) -> None:
        """Covers: KAL-AUTH-046"""
        laptop = await _signed_in(world, world.kowalscy)
        # With the factor off there is nothing to prove.
        response = await laptop.http.post(GUARDED, headers=await laptop.proof())
        assert response.status_code == 200

        secret = await _enrol(world.kowalscy)
        response = await laptop.http.post(GUARDED, headers=await laptop.proof())
        assert (response.status_code, response.json()["error"]["code"]) == (
            403,
            "step_up_required",
        )
        status, _code, _ = await _step_up(laptop, _code_at(secret, 1))
        assert status == 204
        response = await laptop.http.post(GUARDED, headers=await laptop.proof())
        assert response.status_code == 200

        # Eleven minutes on, the proof is old again.
        old = datetime.now(UTC) - timedelta(minutes=11)
        laptop.bucket[session_mod.SESSION_MFA_VERIFIED_AT] = old.isoformat()
        response = await laptop.http.post(GUARDED, headers=await laptop.proof())
        assert response.json()["error"]["code"] == "step_up_required"


class TestAttemptGuard:
    async def test_five_wrong_codes_lock_the_prompt_for_this_member_only(
        self, world: World
    ) -> None:
        """Covers: KAL-AUTH-045"""
        secret = await _enrol(world.kowalscy)
        other_secret = await _enrol(world.nowakowie)
        # Same user id in two families: the count must not be shared.
        assert world.kowalscy.member.user_id == world.nowakowie.member.user_id
        laptop = await _signed_in(world, world.kowalscy)
        answers = [(await _step_up(laptop, "000000"))[:2] for _ in range(5)]
        assert answers == [(422, "step_up_failed")] * 4 + [(429, "too_many_attempts")]

        # Locked: checked before the code is, so a right code is refused too.
        status, code, headers = await _step_up(laptop, _code_at(secret, 1))
        assert (status, code) == (429, "too_many_attempts")
        assert 0 < int(headers["retry-after"]) <= 15 * 60
        assert (await _status(laptop))["step_up_due"] is True

        other = await _signed_in(world, world.nowakowie)
        status, _code, _ = await _step_up(other, _code_at(other_secret, 1))
        assert status == 204

    async def test_a_right_code_clears_the_count(self, world: World) -> None:
        """Covers: KAL-AUTH-045"""
        secret = await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        for _ in range(4):
            assert (await _step_up(laptop, "000000"))[0] == 422
        assert (await _step_up(laptop, _code_at(secret, 1)))[0] == 204
        answers = [(await _step_up(laptop, "000000"))[:2] for _ in range(4)]
        assert answers == [(422, "step_up_failed")] * 4

    async def test_a_counter_store_that_is_down_keeps_the_prompt_shut(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Covers: KAL-AUTH-045"""
        secret = await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        monkeypatch.setattr(step_up_guard.limiter, "store", DownStore())
        response = await laptop.http.post(
            STEP_UP, json={"code": _code_at(secret, 1)}, headers=await laptop.proof()
        )
        assert (response.status_code, response.json()["error"]["code"]) == (
            503,
            "attempts_unavailable",
        )
        assert session_mod.SESSION_MFA_VERIFIED_AT not in laptop.bucket
        assert (await _status(laptop))["step_up_due"] is True


class TestHostedStepUp:
    async def test_the_password_comes_with_the_code(
        self, world: World, hosted: FakeProvider
    ) -> None:
        """Covers: KAL-AUTH-046"""
        await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        assert (await _status(laptop))["factor"] == "hosted"

        status, code, _ = await _step_up(laptop, HOSTED_CODE)
        assert (status, code) == (422, "password_required")
        # Refused before anything was asked: no try counted, nothing sent.
        assert hosted.sign_ins == []

        response = await laptop.http.post(
            STEP_UP,
            json={"code": HOSTED_CODE, "password": HOSTED_PASSWORD},
            headers=await laptop.proof(),
        )
        assert response.status_code == 204
        assert (await _status(laptop))["step_up_due"] is False

    async def test_a_wrong_password_costs_a_try(self, world: World, hosted: FakeProvider) -> None:
        """Covers: KAL-AUTH-045, KAL-AUTH-046"""
        await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        answers = []
        for _ in range(5):
            response = await laptop.http.post(
                STEP_UP,
                json={"code": HOSTED_CODE, "password": "a wrong one"},
                headers=await laptop.proof(),
            )
            error = response.json()["error"]
            answers.append((response.status_code, error["code"], error.get("field")))
            assert "a wrong one" not in response.text
        assert answers == [(422, "step_up_failed", None)] * 4 + [(429, "too_many_attempts", None)]
        response = await laptop.http.post(
            STEP_UP,
            json={"code": HOSTED_CODE, "password": HOSTED_PASSWORD},
            headers=await laptop.proof(),
        )
        assert response.status_code == 429
        assert len(hosted.sign_ins) == 5


class TestStepUpEdges:
    async def test_the_shared_dependency_asks_for_a_browser_session_and_its_data(
        self, world: World, guarded: None
    ) -> None:
        """Covers: KAL-AUTH-046"""
        token = await world.kowalscy.bearer_token()
        await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        bearer = {"Authorization": f"Bearer {token}"}
        response = await laptop.http.post(GUARDED, headers=bearer)
        assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")

        nobody = world.new_browser()
        response = await nobody.http.post(GUARDED, headers=SAME_ORIGIN)
        assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")

        locked = world.new_browser()
        await locked.sign_in(world.kowalscy, unlocked=False)
        response = await locked.http.post(GUARDED, headers=await locked.proof())
        assert (response.status_code, response.json()["error"]["code"]) == (423, "tenant_locked")

    async def test_an_unreadable_factor_costs_no_try(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Covers: KAL-AUTH-046"""
        secret = await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)

        async def unreadable(self: MfaService, user_id: int, code: str) -> bool:
            raise EncryptionError("written under another secret key")

        with monkeypatch.context() as patched:
            patched.setattr(MfaService, "verify_challenge", unreadable)
            for _ in range(7):
                status, code, _ = await _step_up(laptop, "000000")
                assert (status, code) == (409, "mfa_unreadable")
        # Seven refusals later the prompt is not locked.
        status, _code, _ = await _step_up(laptop, _code_at(secret, 1))
        assert status == 204

    async def test_a_spent_hosted_factor_asks_to_enrol_again(self, world: World) -> None:
        """Covers: KAL-AUTH-046"""
        family = world.kowalscy
        with use_tenant(family.member.context(family.key)), use_data_key(family.key):
            async with AsyncSessionFactory() as session:
                session.add(
                    UserMfa(
                        user_id=family.member.user_id,
                        kind=MFA_KIND_SUPABASE,
                        # A provider's row holds its factor id here.
                        totp_secret="factor-1",
                        enabled_at=None,
                    )
                )
                await session.commit()
        laptop = await _signed_in(world, family)
        status = await _status(laptop)
        assert (status["enabled"], status["reenrolment_required"], status["step_up_due"]) == (
            False,
            True,
            False,
        )

    async def test_a_provider_outage_costs_tries(self, world: World, hosted: FakeProvider) -> None:
        """Covers: KAL-AUTH-045

        Not free, on purpose (lane L1 notes): a caller can provoke the provider's
        own errors, and one raised after the password was accepted would make a
        free try a password oracle.
        """
        await _enrol(world.kowalscy)
        laptop = await _signed_in(world, world.kowalscy)
        hosted.down = True
        answers = []
        for _ in range(6):
            response = await laptop.http.post(
                STEP_UP,
                json={"code": HOSTED_CODE, "password": HOSTED_PASSWORD},
                headers=await laptop.proof(),
            )
            answers.append((response.status_code, response.json()["error"]["code"]))
        assert answers == [(503, "external_service")] * 5 + [(429, "too_many_attempts")]
        assert len(hosted.sign_ins) == 5


class TestRedisStore:
    def test_take_back_undoes_one_reserved_try(self) -> None:
        """Covers: KAL-AUTH-045"""
        client = fakeredis.FakeRedis()
        store = RedisStore("secret", client=client)
        now = time.time()
        for _ in range(3):
            store.add_failure("tenant:1:user:1", window_seconds=900, now=now)
        store.take_back("tenant:1:user:1")
        assert store.add_failure("tenant:1:user:1", window_seconds=900, now=now) == 3
        assert 0 < int(client.ttl("kaleta:secret:tenant:1:user:1")) <= 900

    def test_take_back_of_an_expired_count_brings_nothing_back(self) -> None:
        """Covers: KAL-AUTH-045"""
        client = fakeredis.FakeRedis()
        store = RedisStore("secret", client=client)
        store.take_back("tenant:2:user:1")
        assert client.exists("kaleta:secret:tenant:2:user:1") == 0


def _guard(store: object | None = None) -> SecretGuard:
    return SecretGuard(LoginRateLimiter(store=store or MemoryStore()))  # type: ignore[arg-type]


async def _burst(guards: list[SecretGuard], tries: int) -> tuple[int, list[object]]:
    """``tries`` parallel attempts, spread over ``guards``; the last secret is right."""
    evaluated = 0

    async def one(index: int) -> object:
        async def proof() -> bool:
            nonlocal evaluated
            evaluated += 1
            await asyncio.sleep(0.01)
            return index == tries - 1

        try:
            return await guards[index % len(guards)].attempt("tenant:1:user:1", proof)
        except TooManyAttemptsError as exc:
            return exc.code

    answers = await asyncio.gather(*(one(index) for index in range(tries)))
    return evaluated, list(answers)


class TestGuardUnderLoad:
    async def test_parallel_tries_check_no_more_secrets_than_the_limit(self) -> None:
        """Covers: KAL-AUTH-045"""
        guard = _guard()
        evaluated, answers = await _burst([guard], 200)
        assert evaluated <= guard.limiter.max_failures
        assert answers.count("too_many_attempts") >= 200 - guard.limiter.max_failures
        # The right secret came last: refused unchecked, and the key is locked.
        assert answers[-1] == "too_many_attempts"
        assert guard.limiter.is_locked("tenant:1:user:1")

    async def test_replicas_sharing_redis_check_no_more_than_the_limit(self) -> None:
        """Covers: KAL-AUTH-045"""
        client = fakeredis.FakeRedis()
        replicas = [_guard(RedisStore("secret", client=client)) for _ in range(3)]
        evaluated, _answers = await _burst(replicas, 60)
        assert evaluated <= 5
        assert replicas[0].limiter.is_locked("tenant:1:user:1")

    async def test_a_store_that_cannot_be_written_checks_no_secret(self) -> None:
        """Covers: KAL-AUTH-045"""
        guard = _guard(ReadOnlyStore())
        evaluated = 0

        async def proof() -> bool:
            nonlocal evaluated
            evaluated += 1
            return True

        for _ in range(3):
            with pytest.raises(AttemptCounterUnavailableError):
                await guard.attempt("tenant:1:user:1", proof)
        assert evaluated == 0

    async def test_a_free_outcome_gives_the_try_back(self) -> None:
        """Covers: KAL-AUTH-045"""
        guard = _guard()
        key = "tenant:1:user:1"

        async def wrong() -> bool:
            return False

        async def unreadable() -> bool:
            raise EncryptionError("cannot be read")

        for _ in range(4):
            assert await guard.attempt(key, wrong) is False
        for _ in range(3):
            with pytest.raises(EncryptionError):
                await guard.attempt(key, unreadable, free=(EncryptionError,))
        # Still the fifth try: it is the one that locks.
        with pytest.raises(TooManyAttemptsError):
            await guard.attempt(key, wrong)
