# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the API gives Settings → Household → "Delete my account", and how it refuses.

Through real browser sessions (``tests.integration.browser_sessions``) with
encryption on: "jan@example.com" owns the first family, "ewa@example.com" the
second.

Covers: KAL-TEN-009, KAL-AUTH-045, KAL-AUTH-048
"""

from __future__ import annotations

import time
from dataclasses import replace

import httpx
import pyotp
import pytest
from sqlalchemy import text

from kaleta.auth.login_rate_limit import MemoryStore
from kaleta.auth.providers import RegistryAuthProvider
from kaleta.auth.secret_guard import secret_guard, step_up_guard
from kaleta.config import settings
from kaleta.crypto import DataKey, key_ring
from kaleta.crypto.keyring import SharedUnlocksUnavailableError
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.exceptions import ConflictError, UnauthorizedError
from kaleta.models.tenant import Tenant
from kaleta.services.household_service import HouseholdService
from kaleta.services.key_service import KeyService, TenantKeyStore
from kaleta.services.mfa_service import TOTP_INTERVAL, MfaService
from tests.household_helpers import (
    PARTNER,
    PARTNER_PASSPHRASE,
    PASSWORD,
    accept,
    act,
    invite,
    set_up_passphrase,
)
from tests.household_helpers import sign_in as sign_in_member
from tests.integration.browser_sessions import SAME_ORIGIN, Browser, Family, World
from tests.integration.test_session_step_up import DownStore

DELETION = "/api/v1/account/deletion"
DELETE = "/api/v1/account/delete"
HOUSEHOLD = "/api/v1/household"
STEP_UP = "/api/v1/session/step-up"
OWNER_PASSPHRASE = "the passphrase of jan@example.com"


def _error(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """The owner's browser, unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counts of another test's families (numbered from 1 too) must not carry over."""
    monkeypatch.setattr(secret_guard.limiter, "store", MemoryStore())
    monkeypatch.setattr(step_up_guard.limiter, "store", MemoryStore())


class CountingStore(MemoryStore):
    """Remembers the tries reserved and given back."""

    def __init__(self) -> None:
        super().__init__()
        self.taken: list[str] = []
        self.given_back: list[str] = []

    def add_failure(self, key: str, *, window_seconds: float, now: float) -> int:
        self.taken.append(key)
        return super().add_failure(key, window_seconds=window_seconds, now=now)

    def take_back(self, key: str) -> None:
        self.given_back.append(key)
        super().take_back(key)


def _code_at(secret: str, steps: int) -> str:
    """The code ``steps`` periods from now: each one is accepted once."""
    moment = int(time.time()) + steps * TOTP_INTERVAL
    return str(pyotp.TOTP(secret, interval=TOTP_INTERVAL).at(moment))


async def _turn_on_two_factor(family: Family) -> str:
    """Two-factor on for the family's member; the TOTP secret."""
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            mfa = MfaService(session)
            enrolment = await mfa.begin_enrolment(family.member.user_id)
            await mfa.confirm_enrolment(family.member.user_id, _code_at(enrolment.secret, 0))
    return enrolment.secret


async def _tenant_exists(tenant_id: int) -> bool:
    async with AsyncSessionFactory.public() as public:
        return await public.get(Tenant, tenant_id) is not None


async def _schema_exists(schema: str) -> bool:
    async with AsyncSessionFactory.public() as public:
        found = await public.execute(
            text("SELECT 1 FROM information_schema.schemata WHERE schema_name = :name"),
            {"name": schema},
        )
        return found.first() is not None


async def _approved_partner(world: World, family: Family, laptop: Browser) -> Family:
    """ "ania@example.com", invited, joined and approved by the owner's browser."""
    await accept(await invite(family.member, PARTNER))
    partner = await sign_in_member(world.url, PARTNER)
    assert await set_up_passphrase(partner, PARTNER_PASSPHRASE) is None
    key_ring.lock(partner.browser)
    members = {m["email"]: m for m in (await laptop.http.get(HOUSEHOLD)).json()["members"]}
    approved = await laptop.http.post(
        f"{HOUSEHOLD}/members/{members[PARTNER]['member_id']}/approve",
        json={"passphrase": OWNER_PASSPHRASE, "fingerprint": members[PARTNER]["fingerprint"]},
        headers=await laptop.proof(),
    )
    assert approved.status_code == 204, approved.text
    return Family(replace(partner, browser="none"), family.key)


async def _delete(browser: Browser, passphrase: str) -> httpx.Response:
    return await browser.http.post(
        DELETE, json={"passphrase": passphrase}, headers=await browser.proof()
    )


# ── Reading ──────────────────────────────────────────────────────────────────


async def test_the_owner_may_delete_and_sees_who_loses_access(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-TEN-009"""
    await _approved_partner(world, family, laptop)

    response = await laptop.http.get(DELETION)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "allowed": True,
        "members": [
            {"email": "jan@example.com", "role": "owner"},
            {"email": PARTNER, "role": "member"},
        ],
    }


async def test_a_member_who_is_not_the_owner_is_not_offered_it(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-TEN-009"""
    partner = await _approved_partner(world, family, laptop)
    phone = world.new_browser()
    await phone.sign_in(partner)

    response = await phone.http.get(DELETION)

    assert response.json() == {"allowed": False, "members": []}


# ── Deleting ─────────────────────────────────────────────────────────────────


async def test_the_owner_deletes_the_account_and_is_signed_out(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-TEN-009"""
    tenant_id, schema = family.member.tenant_id, family.member.schema
    old_session = laptop.session_id

    deleted = await _delete(laptop, OWNER_PASSPHRASE)

    assert deleted.status_code == 204, deleted.text
    assert not await _tenant_exists(tenant_id)
    assert not await _schema_exists(schema)
    assert laptop.session_id != old_session
    assert key_ring.get(old_session) is None
    assert (await laptop.http.get(DELETION)).status_code == 401
    # The other family is untouched.
    assert await _tenant_exists(world.nowakowie.member.tenant_id)


async def test_a_wrong_passphrase_deletes_nothing(family: Family, laptop: Browser) -> None:
    """Covers: KAL-TEN-009"""
    answer = await _delete(laptop, "not the passphrase")

    assert _error(answer) == (422, "wrong_passphrase")
    assert answer.json()["error"]["field"] == "passphrase"
    assert await _tenant_exists(family.member.tenant_id)
    assert (await laptop.http.get(DELETION)).json()["allowed"] is True


async def test_deleting_locks_after_too_many_wrong_passphrases(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-TEN-009, KAL-AUTH-045"""
    answers = [_error(await _delete(laptop, "not the passphrase")) for _ in range(5)]
    locked = await _delete(laptop, OWNER_PASSPHRASE)

    assert answers == [(422, "wrong_passphrase")] * 4 + [(429, "too_many_attempts")]
    assert _error(locked) == (429, "too_many_attempts")
    assert int(locked.headers["Retry-After"]) > 0
    assert await _tenant_exists(family.member.tenant_id)
    # Another family's owner keeps their own count.
    other = world.new_browser()
    await other.sign_in(world.nowakowie)
    assert _error(await _delete(other, "not the passphrase")) == (422, "wrong_passphrase")


async def test_deleting_fails_closed_while_the_counter_store_is_down(
    family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-AUTH-045"""
    monkeypatch.setattr(secret_guard.limiter, "store", DownStore())

    answer = await _delete(laptop, OWNER_PASSPHRASE)

    assert _error(answer) == (503, "attempts_unavailable")
    assert await _tenant_exists(family.member.tenant_id)


# ── Refusals ─────────────────────────────────────────────────────────────────


async def test_a_member_who_is_not_the_owner_is_refused_and_spends_no_try(
    world: World, family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-TEN-009"""
    counted: list[str] = []

    class CountingStore(MemoryStore):
        def add_failure(self, key: str, *, window_seconds: float, now: float) -> int:
            counted.append(key)
            return super().add_failure(key, window_seconds=window_seconds, now=now)

    partner = await _approved_partner(world, family, laptop)
    phone = world.new_browser()
    await phone.sign_in(partner)
    monkeypatch.setattr(secret_guard.limiter, "store", CountingStore())

    answer = await _delete(phone, PARTNER_PASSPHRASE)

    assert _error(answer) == (403, "forbidden")
    assert counted == []
    assert await _tenant_exists(family.member.tenant_id)


async def test_no_session_a_bearer_token_or_a_missing_csrf_token_is_refused(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-TEN-009, KAL-AUTH-048"""
    token = await family.bearer_token()
    bearer = {"Authorization": f"Bearer {token}"}
    body = {"passphrase": OWNER_PASSPHRASE}
    stranger = world.new_browser()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=world.app), base_url="http://kaleta.test:8080"
    ) as script:
        assert (await script.get(DELETION, headers=bearer)).status_code == 401
        assert (await script.post(DELETE, json=body, headers=bearer)).status_code == 401
    assert (await stranger.http.get(DELETION)).status_code == 401
    assert (await stranger.http.post(DELETE, json=body)).status_code == 401
    no_csrf = await laptop.http.post(DELETE, json=body, headers=SAME_ORIGIN)
    assert _error(no_csrf) == (403, "csrf_failed")

    assert await _tenant_exists(family.member.tenant_id)


async def test_a_locked_session_is_told_to_unlock(world: World, family: Family) -> None:
    """Covers: KAL-TEN-009"""
    locked = world.new_browser()
    await locked.sign_in(family, unlocked=False)

    assert _error(await locked.http.get(DELETION)) == (423, "tenant_locked")
    assert _error(await _delete(locked, OWNER_PASSPHRASE)) == (423, "tenant_locked")
    assert await _tenant_exists(family.member.tenant_id)


async def test_the_passphrase_stays_out_of_the_answer_and_the_log(
    laptop: Browser, caplog: pytest.LogCaptureFixture
) -> None:
    """Covers: KAL-TEN-009"""
    wrong = "a wrong passphrase nobody may read"

    answer = await _delete(laptop, wrong)

    assert wrong not in answer.text
    assert wrong not in caplog.text


# ── Step-up, the guard's give-back, races and the store ──────────────────────


async def test_with_two_factor_on_deleting_needs_a_fresh_step_up(
    world: World, family: Family
) -> None:
    """Covers: KAL-TEN-009

    With the factor off no step-up is asked for
    (``test_the_owner_deletes_the_account_and_is_signed_out``).
    """
    secret = await _turn_on_two_factor(family)
    laptop = world.new_browser()
    await laptop.sign_in(family)

    refused = await _delete(laptop, OWNER_PASSPHRASE)

    assert _error(refused) == (403, "step_up_required")
    assert await _tenant_exists(family.member.tenant_id)

    stepped_up = await laptop.http.post(
        STEP_UP, json={"code": _code_at(secret, 1)}, headers=await laptop.proof()
    )
    assert stepped_up.status_code == 204, stepped_up.text
    deleted = await _delete(laptop, OWNER_PASSPHRASE)
    assert deleted.status_code == 204, deleted.text
    assert not await _tenant_exists(family.member.tenant_id)


async def test_no_key_block_gives_the_try_back(
    family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-AUTH-045"""
    store = CountingStore()
    monkeypatch.setattr(secret_guard.limiter, "store", store)

    async def _none(_self: TenantKeyStore) -> None:
        return None

    monkeypatch.setattr(TenantKeyStore, "load", _none)

    answer = await _delete(laptop, OWNER_PASSPHRASE)

    assert _error(answer) == (404, "not_found")
    assert store.taken == store.given_back != []
    assert await _tenant_exists(family.member.tenant_id)


async def test_a_household_being_re_keyed_gives_the_try_back(
    family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-AUTH-045"""
    store = CountingStore()
    monkeypatch.setattr(secret_guard.limiter, "store", store)

    async def _rekeying(_self: KeyService, _passphrase: str) -> tuple[DataKey, bytes]:
        raise ConflictError("The household is being re-keyed.")

    monkeypatch.setattr(KeyService, "open", _rekeying)

    answer = await _delete(laptop, OWNER_PASSPHRASE)

    assert _error(answer) == (409, "conflict")
    assert store.taken == store.given_back != []
    assert await _tenant_exists(family.member.tenant_id)


async def test_an_owner_who_hands_over_meanwhile_deletes_nothing(
    world: World, family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-TEN-009"""
    await _approved_partner(world, family, laptop)
    members = {m["email"]: m for m in (await laptop.http.get(HOUSEHOLD)).json()["members"]}
    partner_id = int(members[PARTNER]["member_id"])
    opened = KeyService.open

    async def _open_then_hand_over(self: KeyService, passphrase: str) -> tuple[DataKey, bytes]:
        result = await opened(self, passphrase)

        async def _hand_over(service: HouseholdService) -> None:
            await service.transfer_ownership(partner_id)

        await act(family.member, _hand_over)
        return result

    monkeypatch.setattr(KeyService, "open", _open_then_hand_over)

    answer = await _delete(laptop, OWNER_PASSPHRASE)

    assert _error(answer) == (403, "forbidden")
    assert await _tenant_exists(family.member.tenant_id)


async def test_a_shared_store_that_is_down_still_deletes_and_signs_out(
    family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-TEN-009"""
    old_session = laptop.session_id

    def _down(_member_ref: str) -> int:
        raise SharedUnlocksUnavailableError("down")

    monkeypatch.setattr(key_ring, "lock_member", _down)

    deleted = await _delete(laptop, OWNER_PASSPHRASE)

    assert deleted.status_code == 204, deleted.text
    assert not await _tenant_exists(family.member.tenant_id)
    assert laptop.session_id != old_session
    assert key_ring.get(old_session) is None


async def test_the_administrators_login_is_kept_and_starts_an_empty_account(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-TEN-009 — "jan@example.com" signed up first and runs the instance."""
    old_tenant = family.member.tenant_id

    deleted = await _delete(laptop, OWNER_PASSPHRASE)

    assert deleted.status_code == 204, deleted.text
    again = await sign_in_member(world.url, "jan@example.com")
    assert again.tenant_id != old_tenant
    assert await _tenant_exists(again.tenant_id)
    assert await _schema_exists(again.schema)


async def test_anyone_elses_login_goes_with_the_account(world: World) -> None:
    """Covers: KAL-TEN-009"""
    other = world.new_browser()
    await other.sign_in(world.nowakowie)

    deleted = await _delete(other, "the passphrase of ewa@example.com")

    assert deleted.status_code == 204, deleted.text
    with pytest.raises(UnauthorizedError):
        await RegistryAuthProvider().sign_in("ewa@example.com", PASSWORD)


async def test_with_encryption_off_the_danger_zone_is_not_offered(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-TEN-009 — there is no passphrase to prove the deletion with."""
    monkeypatch.setattr(settings, "encryption", "off")

    response = await laptop.http.get(DELETION)

    assert response.json() == {"allowed": False, "members": []}
