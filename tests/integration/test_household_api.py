# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the API gives Settings → Household, and how it refuses.

Through real browser sessions (``tests.integration.browser_sessions``) with
encryption on: the owner of the first family invites "ania@example.com", who
joins through the services as the join page would, and then everything the
Household panel does goes over ``/api/v1/household``.

Covers: KAL-HHS-001, KAL-HHS-003, KAL-HHS-004, KAL-HHS-005, KAL-HHS-006, KAL-HHS-007,
KAL-HHS-008, KAL-HHS-019, KAL-HHS-020
"""

from __future__ import annotations

import time
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import httpx
import pyotp
import pytest
from sqlalchemy import select

from kaleta.auth.login_rate_limit import MemoryStore
from kaleta.auth.secret_guard import secret_guard, step_up_guard
from kaleta.config import settings
from kaleta.crypto import key_ring
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.models.tenant import Tenant, TenantMember
from kaleta.services.mfa_service import TOTP_INTERVAL, MfaService
from tests.household_helpers import (
    PARTNER,
    PARTNER_PASSPHRASE,
    accept,
    invite,
    set_up_passphrase,
    sign_in,
)
from tests.integration.browser_sessions import SAME_ORIGIN, Browser, Family, World
from tests.integration.test_session_step_up import DownStore

HOUSEHOLD = "/api/v1/household"
STEP_UP = "/api/v1/session/step-up"
INVITATIONS = f"{HOUSEHOLD}/invitations"
CANCEL = f"{INVITATIONS}/cancel"
OWNER_PASSPHRASE = "the passphrase of jan@example.com"


def _members(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {m["email"]: m for m in body["members"]}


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


async def _joined_partner(world: World, family: Family, email: str = PARTNER) -> Family:
    """Invited, signed up through the link, passphrase set: waiting for approval."""
    await accept(await invite(family.member, email))
    partner = await sign_in(world.url, email)
    assert await set_up_passphrase(partner, PARTNER_PASSPHRASE) is None
    key_ring.lock(partner.browser)
    return Family(replace(partner, browser="none"), family.key)


async def _approve(laptop: Browser, email: str) -> None:
    member = _members((await laptop.http.get(HOUSEHOLD)).json())[email]
    response = await laptop.http.post(
        f"{HOUSEHOLD}/members/{member['member_id']}/approve",
        json={"passphrase": OWNER_PASSPHRASE, "fingerprint": member["fingerprint"]},
        headers=await laptop.proof(),
    )
    assert response.status_code == 204, response.text


async def _approved_partner(world: World, family: Family, laptop: Browser) -> Family:
    partner = await _joined_partner(world, family)
    await _approve(laptop, PARTNER)
    return partner


async def _member_id(laptop: Browser, email: str) -> int:
    return int(_members((await laptop.http.get(HOUSEHOLD)).json())[email]["member_id"])


async def _roles(tenant_id: int) -> dict[str, str]:
    async with AsyncSessionFactory.public() as public:
        rows = await public.execute(
            select(TenantMember.email, TenantMember.role, TenantMember.status).where(
                TenantMember.tenant_id == tenant_id
            )
        )
        return {email: f"{role.value}/{status.value}" for email, role, status in rows.all()}


async def _key_version(tenant_id: int) -> int:
    async with AsyncSessionFactory.public() as public:
        tenant = await public.get(Tenant, tenant_id)
        assert tenant is not None
        return tenant.key_version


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


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counts of another test's families (numbered from 1 too) must not carry over."""
    monkeypatch.setattr(secret_guard.limiter, "store", MemoryStore())
    monkeypatch.setattr(step_up_guard.limiter, "store", MemoryStore())


# ── Reading ──────────────────────────────────────────────────────────────────


async def test_the_owner_sees_members_with_the_actions_allowed_on_each(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-003"""
    await _joined_partner(world, family)

    response = await laptop.http.get(HOUSEHOLD)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["is_owner"], body["can_leave"]) == (True, False)
    members = _members(body)
    owner, partner = members["jan@example.com"], members[PARTNER]
    assert body["me_member_id"] == owner["member_id"]
    assert (owner["role"], owner["status"], owner["is_me"], owner["actions"]) == (
        "owner",
        "active",
        True,
        [],
    )
    assert (partner["role"], partner["status"], partner["has_keys"]) == ("member", "pending", True)
    assert partner["actions"] == ["approve", "decline"]
    # 8 groups of 4 characters (KAL-HHS-003).
    assert len(partner["fingerprint"].split()) == 8
    assert body["invitations"] == []


async def test_a_pending_member_without_keys_can_only_be_declined(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-004"""
    await accept(await invite(family.member, PARTNER))
    await sign_in(world.url, PARTNER)

    partner = _members((await laptop.http.get(HOUSEHOLD)).json())[PARTNER]

    assert (partner["has_keys"], partner["fingerprint"], partner["actions"]) == (
        False,
        None,
        ["decline"],
    )


async def test_a_member_sees_the_household_but_no_invitations_or_actions(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-003"""
    partner = await _approved_partner(world, family, laptop)
    await invite(family.member, "ola@example.com")
    phone = world.new_browser()
    await phone.sign_in(partner)

    body = (await phone.http.get(HOUSEHOLD)).json()

    assert (body["is_owner"], body["can_leave"], body["invitations"]) == (False, True, [])
    assert [m["actions"] for m in body["members"]] == [[], []]
    assert _members(body)[PARTNER]["is_me"] is True


# ── Invitations ──────────────────────────────────────────────────────────────


async def test_an_invitation_returns_its_link_once_and_uncached(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-HHS-001"""
    created = await laptop.http.post(
        INVITATIONS, json={"email": " Ania@Example.com "}, headers=await laptop.proof()
    )

    assert created.status_code == 201, created.text
    assert created.headers["Cache-Control"] == "no-store"
    body = created.json()
    assert body["email"] == PARTNER
    # Built from the request's base URL while public_url is unset.
    assert body["link"].startswith("http://kaleta.test:8080/join?token=")
    hours = (datetime.fromisoformat(body["expires_at"]) - datetime.now(UTC)).total_seconds() / 3600
    assert 71.9 < hours <= 72
    listed = (await laptop.http.get(HOUSEHOLD)).json()["invitations"]
    assert [i["email"] for i in listed] == [PARTNER]
    assert "link" not in listed[0] and "token" not in listed[0]

    monkeypatch.setattr(settings, "public_url", "https://kaleta.example.org/")
    again = await laptop.http.post(
        INVITATIONS, json={"email": PARTNER}, headers=await laptop.proof()
    )
    assert again.json()["link"].startswith("https://kaleta.example.org/join?token=")


async def test_cancelling_an_invitation_takes_it_off_the_list(laptop: Browser) -> None:
    """Covers: KAL-HHS-001"""
    await laptop.http.post(INVITATIONS, json={"email": PARTNER}, headers=await laptop.proof())

    cancelled = await laptop.http.post(
        CANCEL, json={"email": PARTNER}, headers=await laptop.proof()
    )

    assert cancelled.status_code == 204, cancelled.text
    assert (await laptop.http.get(HOUSEHOLD)).json()["invitations"] == []


async def test_a_bad_address_or_a_member_is_not_invited(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-001"""
    await _joined_partner(world, family)

    bad = await laptop.http.post(INVITATIONS, json={"email": "ania"}, headers=await laptop.proof())
    member = await laptop.http.post(
        INVITATIONS, json={"email": PARTNER}, headers=await laptop.proof()
    )
    other = await laptop.http.post(
        INVITATIONS, json={"email": "ewa@example.com"}, headers=await laptop.proof()
    )

    assert _error(bad) == (422, "validation_error")
    assert _error(member) == (409, "conflict")
    assert _error(other) == (409, "conflict")


# ── Approve and decline ──────────────────────────────────────────────────────


async def test_approving_with_the_passphrase_lets_the_member_in(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-003"""
    await _joined_partner(world, family)

    await _approve(laptop, PARTNER)

    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/active"
    partner = _members((await laptop.http.get(HOUSEHOLD)).json())[PARTNER]
    assert partner["joined_at"] is not None
    assert partner["actions"] == ["make_owner", "remove"]


async def test_approving_with_a_wrong_passphrase_or_another_fingerprint_is_refused(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-003"""
    await _joined_partner(world, family)
    member = _members((await laptop.http.get(HOUSEHOLD)).json())[PARTNER]
    url = f"{HOUSEHOLD}/members/{member['member_id']}/approve"

    wrong = await laptop.http.post(
        url,
        json={"passphrase": "not the passphrase", "fingerprint": member["fingerprint"]},
        headers=await laptop.proof(),
    )
    other_key = await laptop.http.post(
        url,
        json={"passphrase": OWNER_PASSPHRASE, "fingerprint": "AAAA " * 7 + "AAAA"},
        headers=await laptop.proof(),
    )
    no_fingerprint = await laptop.http.post(
        url, json={"passphrase": OWNER_PASSPHRASE}, headers=await laptop.proof()
    )

    assert _error(wrong) == (422, "wrong_passphrase")
    assert wrong.json()["error"]["field"] == "passphrase"
    assert "not the passphrase" not in wrong.text
    assert _error(other_key) == (409, "member_key_changed")
    assert _error(no_fingerprint) == (422, "fingerprint_required")
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/pending"


async def test_declining_takes_the_pending_member_off_the_list(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-004"""
    await _joined_partner(world, family)
    member_id = await _member_id(laptop, PARTNER)

    declined = await laptop.http.post(
        f"{HOUSEHOLD}/members/{member_id}/decline", headers=await laptop.proof()
    )

    assert declined.status_code == 204, declined.text
    assert PARTNER not in _members((await laptop.http.get(HOUSEHOLD)).json())


async def test_approving_locks_after_too_many_wrong_passphrases(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-019, KAL-AUTH-045"""
    await _joined_partner(world, family)
    member = _members((await laptop.http.get(HOUSEHOLD)).json())[PARTNER]
    url = f"{HOUSEHOLD}/members/{member['member_id']}/approve"

    async def _try(passphrase: str) -> httpx.Response:
        return await laptop.http.post(
            url,
            json={"passphrase": passphrase, "fingerprint": member["fingerprint"]},
            headers=await laptop.proof(),
        )

    answers = [_error(await _try("not the passphrase")) for _ in range(5)]
    locked = await _try(OWNER_PASSPHRASE)

    assert answers == [(422, "wrong_passphrase")] * 4 + [(429, "too_many_attempts")]
    assert _error(locked) == (429, "too_many_attempts")
    assert int(locked.headers["Retry-After"]) > 0
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/pending"
    # Another family's owner, whose member ids and user ids are numbered alike,
    # keeps their own count: their wrong try is a wrong passphrase, not a lock.
    await _joined_partner(world, world.nowakowie, "ola@example.com")
    other = world.new_browser()
    await other.sign_in(world.nowakowie)
    theirs = _members((await other.http.get(HOUSEHOLD)).json())["ola@example.com"]
    their_try = await other.http.post(
        f"{HOUSEHOLD}/members/{theirs['member_id']}/approve",
        json={"passphrase": "not the passphrase", "fingerprint": theirs["fingerprint"]},
        headers=await other.proof(),
    )
    assert _error(their_try) == (422, "wrong_passphrase")


async def test_approving_fails_closed_while_the_counter_store_is_down(
    world: World, family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-HHS-019, KAL-AUTH-045"""
    await _joined_partner(world, family)
    member = _members((await laptop.http.get(HOUSEHOLD)).json())[PARTNER]
    monkeypatch.setattr(secret_guard.limiter, "store", DownStore())

    answer = await laptop.http.post(
        f"{HOUSEHOLD}/members/{member['member_id']}/approve",
        json={"passphrase": OWNER_PASSPHRASE, "fingerprint": member["fingerprint"]},
        headers=await laptop.proof(),
    )

    assert _error(answer) == (503, "attempts_unavailable")
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/pending"


# ── Remove, hand over, rename, leave ─────────────────────────────────────────


async def test_removing_a_member_re_keys_by_default_and_signs_them_out(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-005"""
    partner = await _approved_partner(world, family, laptop)
    phone = world.new_browser()
    await phone.sign_in(partner)
    member_id = await _member_id(laptop, PARTNER)

    removed = await laptop.http.delete(
        f"{HOUSEHOLD}/members/{member_id}", headers=await laptop.proof()
    )

    assert removed.status_code == 204, removed.text
    assert await _key_version(family.member.tenant_id) == 2
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/removed"
    assert (await phone.http.get(HOUSEHOLD)).status_code == 401
    # The owner goes on without unlocking again.
    assert (await laptop.http.get(HOUSEHOLD)).status_code == 200


async def test_removing_without_re_keying_keeps_the_key_version(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-006"""
    await _approved_partner(world, family, laptop)
    member_id = await _member_id(laptop, PARTNER)

    removed = await laptop.http.delete(
        f"{HOUSEHOLD}/members/{member_id}",
        params={"rekey": "false"},
        headers=await laptop.proof(),
    )

    assert removed.status_code == 204, removed.text
    assert await _key_version(family.member.tenant_id) == 1
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/removed"


async def test_handing_over_swaps_the_roles(world: World, family: Family, laptop: Browser) -> None:
    """Covers: KAL-HHS-007"""
    await _approved_partner(world, family, laptop)
    member_id = await _member_id(laptop, PARTNER)

    leave = await laptop.http.post(f"{HOUSEHOLD}/leave", headers=await laptop.proof())
    handed = await laptop.http.post(
        f"{HOUSEHOLD}/members/{member_id}/owner", headers=await laptop.proof()
    )

    assert _error(leave) == (409, "conflict")
    assert handed.status_code == 204, handed.text
    assert await _roles(family.member.tenant_id) == {
        "jan@example.com": "member/active",
        PARTNER: "owner/active",
    }
    body = (await laptop.http.get(HOUSEHOLD)).json()
    assert (body["is_owner"], body["can_leave"]) == (False, True)


async def test_handing_over_needs_a_fresh_step_up_with_two_factor_on(
    world: World, family: Family
) -> None:
    """Covers: KAL-HHS-020"""
    secret = await _turn_on_two_factor(family)
    laptop = world.new_browser()
    await laptop.sign_in(family)
    await _approved_partner(world, family, laptop)
    member_id = await _member_id(laptop, PARTNER)
    url = f"{HOUSEHOLD}/members/{member_id}/owner"

    refused = await laptop.http.post(url, headers=await laptop.proof())

    assert _error(refused) == (403, "step_up_required")
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/active"

    stepped_up = await laptop.http.post(
        STEP_UP, json={"code": _code_at(secret, 1)}, headers=await laptop.proof()
    )
    assert stepped_up.status_code == 204, stepped_up.text
    handed = await laptop.http.post(url, headers=await laptop.proof())
    assert handed.status_code == 204, handed.text


async def test_a_member_renames_themselves(laptop: Browser) -> None:
    """Covers: KAL-HHS-003"""
    renamed = await laptop.http.put(
        f"{HOUSEHOLD}/me", json={"display_name": "  Jan   Kowalski "}, headers=await laptop.proof()
    )
    empty = await laptop.http.put(
        f"{HOUSEHOLD}/me", json={"display_name": "   "}, headers=await laptop.proof()
    )

    assert renamed.status_code == 204, renamed.text
    me = _members((await laptop.http.get(HOUSEHOLD)).json())["jan@example.com"]
    assert me["display_name"] == "Jan Kowalski"
    assert _error(empty) == (422, "validation_error")


async def test_a_member_who_leaves_is_signed_out_and_the_household_re_keyed(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-008"""
    partner = await _approved_partner(world, family, laptop)
    phone = world.new_browser()
    await phone.sign_in(partner)
    old_session = phone.session_id

    left = await phone.http.post(f"{HOUSEHOLD}/leave", headers=await phone.proof())

    assert left.status_code == 204, left.text
    assert phone.session_id != old_session
    assert key_ring.get(old_session) is None
    assert await _key_version(family.member.tenant_id) == 2
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/removed"
    assert (await phone.http.get(HOUSEHOLD)).status_code == 401


# ── Refusals ─────────────────────────────────────────────────────────────────


async def test_a_member_cannot_do_the_owners_part(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-019"""
    partner = await _approved_partner(world, family, laptop)
    owner_id = await _member_id(laptop, "jan@example.com")
    phone = world.new_browser()
    await phone.sign_in(partner)
    proof = await phone.proof()

    answers = [
        await phone.http.post(INVITATIONS, json={"email": "ola@example.com"}, headers=proof),
        await phone.http.delete(f"{HOUSEHOLD}/members/{owner_id}", headers=proof),
        await phone.http.post(f"{HOUSEHOLD}/members/{owner_id}/owner", headers=proof),
        await phone.http.post(f"{HOUSEHOLD}/members/{owner_id}/decline", headers=proof),
    ]

    assert [_error(a) for a in answers] == [(403, "forbidden")] * 4


async def test_another_familys_member_is_not_found(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-019"""
    other = world.new_browser()
    await other.sign_in(world.nowakowie)
    foreign_id = _members((await other.http.get(HOUSEHOLD)).json())["ewa@example.com"]["member_id"]
    proof = await laptop.proof()

    answers = [
        await laptop.http.post(
            f"{HOUSEHOLD}/members/{foreign_id}/approve",
            json={"passphrase": OWNER_PASSPHRASE, "fingerprint": "x"},
            headers=proof,
        ),
        await laptop.http.post(f"{HOUSEHOLD}/members/{foreign_id}/decline", headers=proof),
        await laptop.http.delete(f"{HOUSEHOLD}/members/{foreign_id}", headers=proof),
        await laptop.http.post(f"{HOUSEHOLD}/members/{foreign_id}/owner", headers=proof),
    ]

    assert [_error(a) for a in answers] == [(404, "not_found")] * 4
    assert (await _roles(world.nowakowie.member.tenant_id)) == {"ewa@example.com": "owner/active"}


async def test_no_session_a_bearer_token_or_a_missing_csrf_token_is_refused(
    world: World, family: Family, laptop: Browser
) -> None:
    """Covers: KAL-HHS-019"""
    await _joined_partner(world, family)
    member_id = await _member_id(laptop, PARTNER)
    token = await family.bearer_token()
    bearer = {"Authorization": f"Bearer {token}"}
    writes: list[tuple[str, str, dict[str, Any] | None]] = [
        ("POST", INVITATIONS, {"email": "ola@example.com"}),
        ("POST", CANCEL, {"email": PARTNER}),
        ("POST", f"{HOUSEHOLD}/members/{member_id}/approve", {"passphrase": OWNER_PASSPHRASE}),
        ("POST", f"{HOUSEHOLD}/members/{member_id}/decline", None),
        ("DELETE", f"{HOUSEHOLD}/members/{member_id}", None),
        ("POST", f"{HOUSEHOLD}/members/{member_id}/owner", None),
        ("PUT", f"{HOUSEHOLD}/me", {"display_name": "Someone"}),
        ("POST", f"{HOUSEHOLD}/leave", None),
    ]
    stranger = world.new_browser()

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=world.app), base_url="http://kaleta.test:8080"
    ) as script:
        assert (await script.get(HOUSEHOLD, headers=bearer)).status_code == 401
        for method, url, body in writes:
            with_token = await script.request(method, url, json=body, headers=bearer)
            assert with_token.status_code == 401, (method, url, with_token.text)
    assert (await stranger.http.get(HOUSEHOLD)).status_code == 401
    for method, url, body in writes:
        nobody = await stranger.http.request(method, url, json=body)
        assert nobody.status_code == 401, (method, url)
        no_csrf = await laptop.http.request(method, url, json=body, headers=SAME_ORIGIN)
        assert _error(no_csrf) == (403, "csrf_failed"), (method, url)

    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/pending"
    assert [i["email"] for i in (await laptop.http.get(HOUSEHOLD)).json()["invitations"]] == []


async def test_a_member_cannot_approve_or_cancel_and_spends_no_try(
    world: World, family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-HHS-019"""
    counted: list[str] = []

    class CountingStore(MemoryStore):
        def add_failure(self, key: str, *, window_seconds: float, now: float) -> int:
            counted.append(key)
            return super().add_failure(key, window_seconds=window_seconds, now=now)

    partner = await _approved_partner(world, family, laptop)
    await _joined_partner(world, family, "ola@example.com")
    await invite(family.member, "piotr@example.com")
    pending = _members((await laptop.http.get(HOUSEHOLD)).json())["ola@example.com"]
    phone = world.new_browser()
    await phone.sign_in(partner)
    # From here: the tries the member's refused requests would spend.
    monkeypatch.setattr(secret_guard.limiter, "store", CountingStore())

    approve = await phone.http.post(
        f"{HOUSEHOLD}/members/{pending['member_id']}/approve",
        json={"passphrase": "not the passphrase", "fingerprint": pending["fingerprint"]},
        headers=await phone.proof(),
    )
    cancel = await phone.http.post(
        CANCEL, json={"email": "piotr@example.com"}, headers=await phone.proof()
    )

    assert _error(approve) == (403, "forbidden")
    assert _error(cancel) == (403, "forbidden")
    assert counted == []
    invitations = (await laptop.http.get(HOUSEHOLD)).json()["invitations"]
    assert [i["email"] for i in invitations] == ["piotr@example.com"]


async def test_cancelling_another_familys_invitation_leaves_it_open(
    world: World, laptop: Browser
) -> None:
    """Covers: KAL-HHS-019"""
    await invite(world.nowakowie.member, "ola@example.com")

    cancelled = await laptop.http.post(
        CANCEL, json={"email": "ola@example.com"}, headers=await laptop.proof()
    )

    assert cancelled.status_code == 204, cancelled.text
    other = world.new_browser()
    await other.sign_in(world.nowakowie)
    invitations = (await other.http.get(HOUSEHOLD)).json()["invitations"]
    assert [i["email"] for i in invitations] == ["ola@example.com"]


async def test_a_locked_session_is_told_to_unlock(world: World, family: Family) -> None:
    """Covers: KAL-HHS-019"""
    locked = world.new_browser()
    await locked.sign_in(family, unlocked=False)

    assert _error(await locked.http.get(HOUSEHOLD)) == (423, "tenant_locked")
    invited = await locked.http.post(
        INVITATIONS, json={"email": "ola@example.com"}, headers=await locked.proof()
    )
    assert _error(invited) == (423, "tenant_locked")


async def test_with_encryption_off_approving_asks_for_no_passphrase(
    world: World, family: Family, laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-HHS-003"""
    await accept(await invite(family.member, PARTNER))
    await sign_in(world.url, PARTNER)
    member_id = await _member_id(laptop, PARTNER)
    monkeypatch.setattr(settings, "encryption", "off")

    approved = await laptop.http.post(
        f"{HOUSEHOLD}/members/{member_id}/approve", json={}, headers=await laptop.proof()
    )

    assert approved.status_code == 204, approved.text
    assert (await _roles(family.member.tenant_id))[PARTNER] == "member/active"
