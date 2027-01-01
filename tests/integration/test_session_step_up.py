# SPDX-License-Identifier: AGPL-3.0-or-later
"""Step-up over the API, and the attempt guard every secret prompt goes through.

Through the real session middleware (``tests.integration.browser_sessions``): two
families whose members both have user id 1, so a count keyed by the user id alone
would be shared between them.

Covers: KAL-AUTH-045, KAL-AUTH-046
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from fastapi import Depends
from redis.exceptions import ConnectionError as RedisConnectionError

from kaleta.api.deps import require_fresh_step_up
from kaleta.auth import session as session_mod
from kaleta.auth.login_rate_limit import MemoryStore
from kaleta.auth.secret_guard import secret_guard, step_up_guard
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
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

    def lock(self, key: str, *, until: float, now: float) -> None:
        raise RedisConnectionError("down")

    def locked_until(self, key: str) -> float:
        raise RedisConnectionError("down")

    def clear(self, key: str) -> None:
        raise RedisConnectionError("down")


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
