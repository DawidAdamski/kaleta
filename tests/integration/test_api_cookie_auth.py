# SPDX-License-Identifier: AGPL-3.0-or-later
"""API auth: what a session cookie needs, next to a bearer token, for reads and writes.

``test_session_writes.py`` has every way a cookie write is refused; here are the
three cases of KAL-AUTH-010 side by side, over a real session.
"""

from __future__ import annotations

import pytest

from kaleta.auth import session as session_mod
from tests.integration.browser_sessions import ACCOUNTS, SAME_ORIGIN, Browser, World
from tests.integration.conftest import ACCOUNT_PAYLOAD


@pytest.fixture
async def laptop(world: World) -> Browser:
    """A browser signed in to the first family."""
    signed_in = world.new_browser()
    await signed_in.sign_in(world.kowalscy)
    return signed_in


async def test_cookie_auth_allows_get(laptop: Browser) -> None:
    """Covers: KAL-AUTH-010"""
    resp = await laptop.http.get(ACCOUNTS)
    assert resp.status_code == 200


async def test_cookie_auth_rejects_post_without_the_csrf_proof(
    world: World, laptop: Browser
) -> None:
    """Covers: KAL-AUTH-010"""
    resp = await laptop.http.post(ACCOUNTS, json=ACCOUNT_PAYLOAD, headers=SAME_ORIGIN)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "csrf_failed"
    assert (await world.kowalscy.rows())["accounts"] == []


async def test_bearer_still_allows_post(api_client) -> None:
    """Covers: KAL-AUTH-010"""
    resp = await api_client.post("/api/v1/accounts/", json=ACCOUNT_PAYLOAD)
    assert resp.status_code == 201


async def test_a_session_with_a_password_to_replace_gets_no_api(laptop: Browser) -> None:
    """Covers: KAL-ADM-009 — the page guard holds it on /change-password; the API says no."""
    laptop.bucket[session_mod.SESSION_SET_BY_ADMIN] = True
    resp = await laptop.http.get(ACCOUNTS)
    assert resp.status_code == 401
    assert resp.json()["error"]["message"] == "Choose your own password in the browser first."
