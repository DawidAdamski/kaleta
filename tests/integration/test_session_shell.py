# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the SPA's shell writes about its own session: signing out, and how to look.

Through the real session middleware (``tests.integration.browser_sessions``).

Covers: KAL-SPA-015, KAL-SPA-016
"""

from __future__ import annotations

import json
import time
from typing import Any

import fakeredis
import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from kaleta.auth import session as session_mod
from kaleta.auth.key_share import RedisSharedUnlocks, pepper
from kaleta.crypto import key_ring
from kaleta.crypto.session_share import new_share
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.tenant_schemas import quote_schema
from kaleta.db.types import use_data_key
from kaleta.models.audit_log import AuditLog
from kaleta.services.auth_service import AuthService
from tests.integration.browser_sessions import (
    CSRF_HEADER,
    SAME_ORIGIN,
    SESSION,
    Browser,
    Family,
    World,
)

FOREIGN = {"Sec-Fetch-Site": "cross-site"}


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


async def _sign_outs(family: Family) -> list[tuple[int | None, dict[str, Any]]]:
    """The recorded sign-outs: who, and what the entry says."""
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            rows = (
                await session.execute(select(AuditLog).where(AuditLog.operation == "AUTH"))
            ).scalars()
            entries = [(row.user_id, json.loads(row.new_data or "{}")) for row in rows]
    return [entry for entry in entries if entry[1]["event"] == "logout"]


async def _is_signed_in(browser: Browser) -> bool:
    return (await browser.http.get(SESSION)).status_code == 200


# ── Signing out ──────────────────────────────────────────────────────────────


async def test_signing_out_ends_the_session_and_changes_its_id(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-SPA-015"""
    old_id, old_bucket = laptop.session_id, laptop.bucket
    old_cookie = laptop.http.cookies[session_mod.SESSION_COOKIE_NAME]
    old_bucket["dark_mode"] = True

    response = await laptop.http.delete(SESSION, headers=await laptop.proof())

    assert (response.status_code, response.content) == (204, b"")
    assert await _sign_outs(family) == [
        (
            family.member.user_id,
            {"event": "logout", "username": "jan@example.com", "success": True},
        )
    ]
    assert key_ring.get(old_id) is None
    assert laptop.session_id != old_id
    assert dict(old_bucket) == {}
    # The browser keeps how it looks, and nothing about who was signed in.
    assert dict(laptop.bucket) == {"dark_mode": True}
    assert not await _is_signed_in(laptop)

    # Whoever kept the old cookie has nothing either.
    laptop.http.cookies.clear()
    laptop.http.cookies.set(session_mod.SESSION_COOKIE_NAME, old_cookie, domain="kaleta.test")
    assert laptop.session_id == old_id
    assert not await _is_signed_in(laptop)


async def test_a_sign_out_that_cannot_be_recorded_still_signs_out(
    laptop: Browser,
    family: Family,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Covers: KAL-SPA-015"""

    async def _refuse(_service: AuthService, *, username: str | None) -> None:
        raise OperationalError("INSERT", {"username": username}, Exception("disk full"))

    monkeypatch.setattr(AuthService, "record_logout", _refuse)

    response = await laptop.http.delete(SESSION, headers=await laptop.proof())

    assert response.status_code == 204
    assert not await _is_signed_in(laptop)
    assert "could not be recorded: OperationalError" in caplog.text
    assert "jan@example.com" not in caplog.text


async def test_signing_out_drops_the_key_share_of_this_session_only(
    world: World, family: Family, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-SPA-015 — another replica cannot rebuild the unlock."""
    shared = RedisSharedUnlocks(client=fakeredis.FakeRedis())
    monkeypatch.setattr(key_ring, "_shared", shared)
    laptop, phone = world.new_browser(), world.new_browser()
    for browser in (laptop, phone):
        await browser.sign_in(family)
        assert key_ring.bind(
            browser.session_id, new_share(), pepper(), ttl_seconds=3600, now=time.time()
        )
    old_id = laptop.session_id
    assert shared.load(old_id) is not None

    response = await laptop.http.delete(SESSION, headers=await laptop.proof())

    assert response.status_code == 204
    member = family.member
    member_ref = f"tenant:{member.tenant_id}:user:{member.user_id}"
    assert shared.load(old_id) is None
    assert shared.state(member.tenant_id, member_ref, old_id)[1] is True
    assert shared.load(phone.session_id) is not None
    assert await _is_signed_in(phone)


async def test_the_record_of_a_sign_out_is_encrypted(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-015 — the key is still at hand when the entry is written."""
    await laptop.http.delete(SESSION, headers=await laptop.proof())
    schema = quote_schema(family.member.schema)
    async with AsyncSessionFactory.public() as public:
        stored = await public.scalars(
            text(f"SELECT new_data FROM {schema}.audit_log WHERE operation = 'AUTH'")
        )
        assert [b"jan@example.com" in blob for blob in stored] == [False]


async def test_a_locked_member_can_sign_out(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-015"""
    key_ring.lock(laptop.session_id)
    response = await laptop.http.delete(SESSION, headers=await laptop.proof())
    assert response.status_code == 204
    assert len(await _sign_outs(family)) == 1
    assert not await _is_signed_in(laptop)


@pytest.mark.parametrize("refusal", ["cross_origin", "csrf_failed"])
async def test_another_page_cannot_sign_a_member_out(
    laptop: Browser, family: Family, refusal: str
) -> None:
    """Covers: KAL-SPA-015"""
    old_id = laptop.session_id
    headers = {**await laptop.proof(), **FOREIGN} if refusal == "cross_origin" else SAME_ORIGIN
    response = await laptop.http.delete(SESSION, headers=headers)
    assert (response.status_code, response.json()["error"]["code"]) == (403, refusal)
    assert await _sign_outs(family) == []
    assert laptop.session_id == old_id
    assert key_ring.get(old_id) is not None
    assert await _is_signed_in(laptop)


async def test_a_bearer_token_has_no_session_to_end(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-015"""
    headers = {**await laptop.proof(), "Authorization": f"Bearer {await family.bearer_token()}"}
    assert (await laptop.http.delete(SESSION, headers=headers)).status_code == 401
    assert await _is_signed_in(laptop)


# ── Dark mode and the sidebar ────────────────────────────────────────────────


async def _save(browser: Browser, body: object) -> httpx.Response:
    return await browser.http.patch(SESSION, json=body, headers=await browser.proof())


async def test_the_look_of_this_browser_is_kept(laptop: Browser) -> None:
    """Under the keys that ``views/layout.py`` reads.

    Covers: KAL-SPA-016
    """
    assert (await _save(laptop, {"dark_mode": True})).status_code == 204
    assert laptop.bucket["dark_mode"] is True
    assert "sidebar_mini" not in laptop.bucket

    assert (await _save(laptop, {"sidebar_mini": True})).status_code == 204
    assert (laptop.bucket["dark_mode"], laptop.bucket["sidebar_mini"]) == (True, True)
    assert (await _save(laptop, {"dark_mode": False, "sidebar_mini": None})).status_code == 204

    session = (await laptop.http.get(SESSION)).json()
    assert (session["dark_mode"], session["sidebar_mini"]) == (False, True)


async def test_a_demo_instance_shows_its_notice_until_it_is_closed(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under the key that ``views/layout.py`` reads, so both halves agree.

    Covers: KAL-PLT-001
    """
    monkeypatch.setattr(session_mod.settings, "demo", True)
    assert (await laptop.http.get(SESSION)).json()["demo_banner"] is True

    assert (await _save(laptop, {"demo_banner_dismissed": True})).status_code == 204
    assert laptop.bucket["demo_banner_dismissed"] is True
    assert (await laptop.http.get(SESSION)).json()["demo_banner"] is False
    # Only closing it is a choice: the notice cannot be asked back.
    assert (await _save(laptop, {"demo_banner_dismissed": False})).status_code == 422


async def test_an_ordinary_instance_has_no_demo_notice(laptop: Browser) -> None:
    """Covers: KAL-PLT-001"""
    assert (await laptop.http.get(SESSION)).json()["demo_banner"] is False


async def test_the_session_tells_the_drawer_what_sits_below_the_index(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The flags the NiceGUI drawer reads, so both drawers show the same entries.

    Covers: KAL-ADM-007, KAL-NAV-010
    """
    laptop.bucket[session_mod.SESSION_INSTANCE_ADMIN] = False
    monkeypatch.setattr(session_mod.settings, "api_docs", False)
    session = (await laptop.http.get(SESSION)).json()
    assert (session["instance_admin"], session["api_docs"]) == (False, False)

    laptop.bucket[session_mod.SESSION_INSTANCE_ADMIN] = True
    monkeypatch.setattr(session_mod.settings, "api_docs", True)
    session = (await laptop.http.get(SESSION)).json()
    assert (session["instance_admin"], session["api_docs"]) == (True, True)


async def test_the_look_can_change_while_the_data_is_locked(laptop: Browser) -> None:
    """Covers: KAL-SPA-016"""
    key_ring.lock(laptop.session_id)
    assert (await _save(laptop, {"dark_mode": True})).status_code == 204
    assert laptop.bucket["dark_mode"] is True


async def test_the_accounts_page_is_kept_as_it_was_left(laptop: Browser) -> None:
    """Covers: KAL-ACC-013 — and the look of the shell stays as it is."""
    assert (await _save(laptop, {"dark_mode": True})).status_code == 204
    folded = ["type:cash", "institution:12", "institution:none"]
    look = {"accounts_group_by": "institution", "accounts_collapsed": folded}
    assert (await _save(laptop, look)).status_code == 204
    assert (await _save(laptop, {"sidebar_mini": True})).status_code == 204

    session = (await laptop.http.get(SESSION)).json()
    assert (session["accounts_group_by"], session["accounts_collapsed"]) == ("institution", folded)
    assert (session["dark_mode"], session["sidebar_mini"]) == (True, True)

    assert (await _save(laptop, {"accounts_collapsed": []})).status_code == 204
    session = (await laptop.http.get(SESSION)).json()
    assert (session["accounts_group_by"], session["accounts_collapsed"]) == ("institution", [])


@pytest.mark.parametrize(
    ("stored", "grouping", "folded"),
    [
        (
            {"accounts_collapsed": ["type:Cash", "type:savings", "institution:mBank"]},
            "type",
            ["type:savings"],
        ),
        ({"accounts_collapsed": "type:cash", "accounts_group_by": "colour"}, "type", []),
        (
            {"accounts_collapsed": [7, "type:cash\n"], "accounts_group_by": "institution"},
            "institution",
            [],
        ),
    ],
)
async def test_what_an_older_version_kept_does_no_harm(
    laptop: Browser, stored: dict[str, Any], grouping: str, folded: list[str]
) -> None:
    """Covers: KAL-ACC-013 — it named the groups by their labels."""
    laptop.bucket.update(stored)
    response = await laptop.http.get(SESSION)
    assert response.status_code == 200
    session = response.json()
    assert (session["accounts_group_by"], session["accounts_collapsed"]) == (grouping, folded)


@pytest.mark.parametrize(
    "body",
    [
        {"dark_mode": "yes"},
        {"dark_mode": 1},
        {"sidebar_mini": []},
        {"user_id": 2},
        ["dark_mode"],
        {"accounts_group_by": "colour"},
        {"accounts_collapsed": ["type:Gotówka"]},
        {"accounts_collapsed": ["institution:0"]},
        {"accounts_collapsed": ["type:cash"] * 1001},
    ],
)
async def test_anything_else_is_refused_and_nothing_is_kept(laptop: Browser, body: object) -> None:
    """Covers: KAL-SPA-016 — the bucket also holds who is signed in."""
    before = dict(laptop.bucket)
    assert (await _save(laptop, body)).status_code == 422
    assert dict(laptop.bucket) == before


@pytest.mark.parametrize("headers", [SAME_ORIGIN, {**SAME_ORIGIN, CSRF_HEADER: "0" * 64}])
async def test_the_look_needs_the_proof_of_a_write(
    laptop: Browser, headers: dict[str, str]
) -> None:
    """Covers: KAL-SPA-016"""
    response = await laptop.http.patch(SESSION, json={"dark_mode": True}, headers=headers)
    assert (response.status_code, response.json()["error"]["code"]) == (403, "csrf_failed")
    assert "dark_mode" not in laptop.bucket
