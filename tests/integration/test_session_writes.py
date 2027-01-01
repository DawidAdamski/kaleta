# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a browser session may write through the API, and what it may not.

Every request goes through the real session middleware with a cookie the app
itself set (``tests.integration.browser_sessions``). A refusal is three facts:
the status, the error code, and rows that are as they were.

Covers: KAL-SPA-001, KAL-SPA-002, KAL-SPA-003, KAL-SPA-004, KAL-SPA-011,
KAL-SPA-012, KAL-SPA-013, KAL-SPA-014, KAL-TEN-027
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from kaleta.auth import session as session_mod
from kaleta.auth.csrf import derive_csrf_token
from kaleta.auth.revocation_cache import revocation_cache
from kaleta.config import settings
from kaleta.crypto import key_ring
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.tenant_schemas import quote_schema
from kaleta.models.tenant import TenantStatus
from kaleta.services.auth_service import AuthService
from tests.integration.browser_sessions import (
    ACCOUNTS,
    BASE_URL,
    CSRF_HEADER,
    SAME_ORIGIN,
    SESSION,
    Browser,
    Family,
    World,
)
from tests.integration.conftest import ACCOUNT_PAYLOAD

HOLDING_PAYLOAD = {
    "name": "World ETF",
    "kind": "etf",
    "currency": "PLN",
    "first_purchase": {"purchased_on": "2026-01-15", "units": "10", "unit_price": "420.00"},
}
OTHER_SITE = "https://other.example"


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


Headers = Mapping[str, str] | list[tuple[bytes, bytes]]


async def _post(laptop: Browser, headers: Headers) -> httpx.Response:
    return await laptop.http.post(ACCOUNTS, json=ACCOUNT_PAYLOAD, headers=headers)


async def _assert_refused(
    laptop: Browser, family: Family, headers: Headers, status: int, code: str
) -> None:
    before = await family.rows()
    response = await _post(laptop, headers)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert await family.rows() == before


def _ago(**kwargs: float) -> str:
    return (datetime.now(UTC) - timedelta(**kwargs)).isoformat()


# ── A write our own page sent ────────────────────────────────────────────────


async def test_a_same_origin_write_with_the_token_succeeds(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-001"""
    response = await _post(laptop, await laptop.proof())

    assert response.status_code == 201
    assert await family.rows() == {"accounts": [(1, "Main Checking")], "holdings": []}


async def test_every_unsafe_method_works_with_the_proof(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-001"""
    proof = await laptop.proof()
    http = laptop.http
    assert (await _post(laptop, proof)).status_code == 201
    holding = await http.post("/api/v1/holdings/", json=HOLDING_PAYLOAD, headers=proof)
    assert holding.status_code == 201, holding.text

    put = await http.put(f"{ACCOUNTS}1", json={"name": "Joint"}, headers=proof)
    patch = await http.patch("/api/v1/holdings/1", json={"name": "Bonds"}, headers=proof)
    assert (put.status_code, patch.status_code) == (200, 200)
    assert await family.rows() == {"accounts": [(1, "Joint")], "holdings": [(1, "Bonds")]}

    assert (await http.delete(f"{ACCOUNTS}1", headers=proof)).status_code == 204
    assert await family.rows() == {"accounts": [], "holdings": [(1, "Bonds")]}


async def test_a_read_needs_no_proof(laptop: Browser) -> None:
    """Covers: KAL-AUTH-010"""
    assert (await laptop.http.get(ACCOUNTS)).status_code == 200


# ── The request's origin ─────────────────────────────────────────────────────


@pytest.mark.parametrize("site", ["same-site", "cross-site", "none", ""])
async def test_a_write_the_browser_marks_as_foreign_is_refused(
    laptop: Browser, family: Family, site: str
) -> None:
    """Covers: KAL-SPA-003"""
    headers = {CSRF_HEADER: await laptop.csrf_token(), "Sec-Fetch-Site": site}
    await _assert_refused(laptop, family, headers, 403, "cross_origin")


async def test_a_matching_origin_does_not_outweigh_the_browsers_verdict(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-SPA-003"""
    headers = {
        CSRF_HEADER: await laptop.csrf_token(),
        "Sec-Fetch-Site": "cross-site",
        "Origin": BASE_URL,
    }
    await _assert_refused(laptop, family, headers, 403, "cross_origin")


@pytest.mark.parametrize(
    "origin", ["http://kaleta.test:9090", "http://kaleta.test", OTHER_SITE, "null", None]
)
async def test_without_fetch_metadata_the_origin_has_to_match(
    laptop: Browser, family: Family, origin: str | None
) -> None:
    """Covers: KAL-SPA-003"""
    headers = {CSRF_HEADER: await laptop.csrf_token()}
    if origin is not None:
        headers["Origin"] = origin
    await _assert_refused(laptop, family, headers, 403, "cross_origin")


async def test_a_forwarded_host_is_not_read(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-003"""
    headers = {
        CSRF_HEADER: await laptop.csrf_token(),
        "Origin": OTHER_SITE,
        "X-Forwarded-Host": "other.example",
    }
    await _assert_refused(laptop, family, headers, 403, "cross_origin")


async def test_without_fetch_metadata_a_matching_origin_passes(laptop: Browser) -> None:
    """Covers: KAL-SPA-001 — plain HTTP on a home network."""
    headers = {CSRF_HEADER: await laptop.csrf_token(), "Origin": BASE_URL}
    assert (await _post(laptop, headers)).status_code == 201


async def test_the_public_url_is_an_origin_of_ours(
    laptop: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-SPA-001 — a proxy that rewrites ``Host``."""
    monkeypatch.setattr(settings, "public_url", "https://money.example/")
    headers = {CSRF_HEADER: await laptop.csrf_token(), "Origin": "https://money.example"}
    assert (await _post(laptop, headers)).status_code == 201


# ── The session's token ──────────────────────────────────────────────────────


@pytest.mark.parametrize("token", [None, "", "0" * 64])
async def test_a_write_without_the_token_is_refused(
    laptop: Browser, family: Family, token: str | None
) -> None:
    """Covers: KAL-SPA-002, KAL-AUTH-010"""
    headers = dict(SAME_ORIGIN) if token is None else {**SAME_ORIGIN, CSRF_HEADER: token}
    await _assert_refused(laptop, family, headers, 403, "csrf_failed")


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
async def test_every_unsafe_method_needs_both_proofs(
    laptop: Browser, family: Family, method: str
) -> None:
    """Covers: KAL-SPA-002, KAL-SPA-003"""
    proof = await laptop.proof()
    assert (await _post(laptop, proof)).status_code == 201
    holding = await laptop.http.post("/api/v1/holdings/", json=HOLDING_PAYLOAD, headers=proof)
    assert holding.status_code == 201, holding.text
    before = await family.rows()
    url = "/api/v1/holdings/1" if method == "PATCH" else f"{ACCOUNTS}1"
    body = None if method == "DELETE" else {"name": "Changed"}

    no_token = await laptop.http.request(method, url, json=body, headers=SAME_ORIGIN)
    foreign = await laptop.http.request(
        method, url, json=body, headers={**proof, "Sec-Fetch-Site": "cross-site"}
    )

    assert (no_token.status_code, no_token.json()["error"]["code"]) == (403, "csrf_failed")
    assert (foreign.status_code, foreign.json()["error"]["code"]) == (403, "cross_origin")
    assert await family.rows() == before


async def test_a_token_from_before_sign_in_is_refused(world: World, family: Family) -> None:
    """Covers: KAL-SPA-002"""
    laptop = world.new_browser()
    await laptop.http.get("/api/v1/health")
    early = derive_csrf_token(settings.secret_key, laptop.session_id)
    await laptop.sign_in(family)
    await _assert_refused(laptop, family, {**SAME_ORIGIN, CSRF_HEADER: early}, 403, "csrf_failed")


async def test_a_token_from_before_a_rotation_is_refused(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-002"""
    old = await laptop.proof()
    await laptop.sign_in(family)
    await _assert_refused(laptop, family, old, 403, "csrf_failed")
    assert (await _post(laptop, await laptop.proof())).status_code == 201


async def test_another_sessions_token_is_refused(
    world: World, laptop: Browser, family: Family
) -> None:
    """Covers: KAL-SPA-002 — even one of the same member."""
    other = world.new_browser()
    await other.sign_in(family)
    await _assert_refused(laptop, family, await other.proof(), 403, "csrf_failed")


async def test_a_token_that_is_not_ascii_is_refused(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-002"""
    headers = [(b"sec-fetch-site", b"same-origin"), (b"x-kaleta-csrf", "żółw".encode())]
    await _assert_refused(laptop, family, headers, 403, "csrf_failed")


async def test_a_repeated_token_is_refused(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-002"""
    token = (b"x-kaleta-csrf", (await laptop.csrf_token()).encode())
    headers = [(b"sec-fetch-site", b"same-origin"), token, token]
    await _assert_refused(laptop, family, headers, 403, "csrf_failed")


# ── The session itself ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("stamp", "hours"),
    [(session_mod.SESSION_LOGIN_AT, 73), (session_mod.SESSION_LAST_SEEN_AT, 13)],
)
async def test_an_expired_session_cannot_write(
    laptop: Browser, family: Family, stamp: str, hours: int
) -> None:
    """Covers: KAL-SPA-004"""
    proof = await laptop.proof()
    laptop.bucket[stamp] = _ago(hours=hours)
    await _assert_refused(laptop, family, proof, 401, "unauthorized")


async def test_a_revoked_session_cannot_write(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-004"""
    proof = await laptop.proof()
    member = family.member
    with use_tenant(member.context()):
        async with AsyncSessionFactory() as session:
            await AuthService(session).revoke_sessions(member.user_id)
    revocation_cache.forget(member.user_id, tenant_id=member.tenant_id)
    await _assert_refused(laptop, family, proof, 401, "unauthorized")


async def test_a_browser_that_never_signed_in_cannot_write(world: World, family: Family) -> None:
    """Covers: KAL-SPA-004"""
    laptop = world.new_browser()
    await laptop.http.get("/api/v1/health")
    token = derive_csrf_token(settings.secret_key, laptop.session_id)
    await _assert_refused(laptop, family, {**SAME_ORIGIN, CSRF_HEADER: token}, 401, "unauthorized")


async def test_a_locked_family_cannot_write_and_the_session_says_so(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-SPA-011"""
    laptop.bucket["language"] = "pl"
    key_ring.lock(laptop.session_id)

    session = await laptop.http.get(SESSION)
    assert session.status_code == 200
    assert session.json()["locked"] is True
    assert session.json()["language"] == "pl"

    await _assert_refused(laptop, family, await laptop.proof(), 423, "tenant_locked")


async def test_a_member_with_a_password_to_change_cannot_write(
    laptop: Browser, family: Family
) -> None:
    """Covers: KAL-SPA-012"""
    proof = await laptop.proof()
    laptop.bucket[session_mod.SESSION_SET_BY_ADMIN] = True
    await _assert_refused(laptop, family, proof, 401, "unauthorized")
    assert (await laptop.http.get(SESSION)).status_code == 401


@pytest.mark.parametrize("status", [s for s in TenantStatus if s is not TenantStatus.ACTIVE])
async def test_a_session_of_an_inactive_family_is_refused(
    laptop: Browser, family: Family, status: TenantStatus
) -> None:
    """Covers: KAL-SPA-013"""
    proof = await laptop.proof()
    await family.set_status(status)

    await _assert_refused(laptop, family, proof, 401, "unauthorized")
    for path in (ACCOUNTS, SESSION):
        read = await laptop.http.get(path)
        assert (read.status_code, read.json()["error"]["code"]) == (401, "unauthorized")

    await family.set_status(TenantStatus.ACTIVE)
    assert (await _post(laptop, proof)).status_code == 201


async def test_a_session_of_a_deleted_family_is_refused(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-013 — its schema is gone, so nothing in it may be asked."""
    proof = await laptop.proof()
    async with AsyncSessionFactory.public() as public:
        await public.execute(text(f"DROP SCHEMA {quote_schema(family.member.schema)} CASCADE"))
        await public.execute(
            text("DELETE FROM public.tenants WHERE id = :id"), {"id": family.member.tenant_id}
        )
        await public.commit()
    revocation_cache.clear()

    for response in (await laptop.http.get(ACCOUNTS), await _post(laptop, proof)):
        assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")


async def test_a_session_whose_family_moved_is_refused(laptop: Browser, family: Family) -> None:
    """Covers: KAL-TEN-027 — the registry was rebuilt and the id now names another schema.

    Before, the guard read the revocation watermark from the schema the cookie named,
    which is gone, and every read answered 500.
    """
    proof = await laptop.proof()
    laptop.bucket[session_mod.SESSION_TENANT_SCHEMA] = "t_0123456789ab"
    revocation_cache.clear()

    for response in (
        await laptop.http.get(ACCOUNTS),
        await laptop.http.get(SESSION),
        await _post(laptop, proof),
    ):
        assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")


@pytest.mark.parametrize("refusal", ["cross_origin", "csrf_failed", "tenant_locked"])
async def test_a_refused_write_is_not_activity(
    laptop: Browser, family: Family, refusal: str
) -> None:
    """Covers: KAL-SPA-014"""
    proof = await laptop.proof()
    if refusal == "cross_origin":
        proof["Sec-Fetch-Site"] = "cross-site"
    elif refusal == "csrf_failed":
        del proof[CSRF_HEADER]
    else:
        key_ring.lock(laptop.session_id)
    last_seen = _ago(hours=11)
    laptop.bucket[session_mod.SESSION_LAST_SEEN_AT] = last_seen

    status = 423 if refusal == "tenant_locked" else 403
    await _assert_refused(laptop, family, proof, status, refusal)

    assert laptop.bucket[session_mod.SESSION_LAST_SEEN_AT] == last_seen


async def test_an_accepted_write_is_activity(laptop: Browser) -> None:
    """Covers: KAL-SPA-014"""
    proof = await laptop.proof()
    last_seen = _ago(hours=11)
    laptop.bucket[session_mod.SESSION_LAST_SEEN_AT] = last_seen
    assert (await _post(laptop, proof)).status_code == 201
    assert laptop.bucket[session_mod.SESSION_LAST_SEEN_AT] != last_seen


# ── A bearer token beside the cookie ─────────────────────────────────────────


@pytest.mark.parametrize("token", ["not-a-token", "kt_1_wrong"])
async def test_an_invalid_bearer_does_not_fall_back_to_the_cookie(
    laptop: Browser, family: Family, token: str
) -> None:
    """Covers: KAL-SPA-002"""
    headers = {**await laptop.proof(), "Authorization": f"Bearer {token}"}
    await _assert_refused(laptop, family, headers, 401, "unauthorized")


async def test_a_bearer_writes_to_its_own_family_whatever_the_cookie_says(
    world: World, laptop: Browser, family: Family
) -> None:
    """Covers: KAL-AUTH-010 — and it needs neither an origin nor a CSRF token."""
    other_family = world.nowakowie
    # A bearer token rides on a browser its member has unlocked.
    await world.new_browser().sign_in(other_family)
    bearer = {"Authorization": f"Bearer {await other_family.bearer_token()}"}

    assert (await _post(laptop, bearer)).status_code == 201
    assert (await family.rows())["accounts"] == []
    assert (await other_family.rows())["accounts"] == [(1, "Main Checking")]


async def test_a_bearer_is_refused_the_session(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-002 — a script never gets a CSRF token."""
    bearer = {"Authorization": f"Bearer {await family.bearer_token()}"}
    assert (await laptop.http.get(ACCOUNTS, headers=bearer)).status_code == 200
    response = await laptop.http.get(SESSION, headers=bearer)
    assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")
    assert "csrf_token" not in response.text


# ── GET /api/v1/session ──────────────────────────────────────────────────────


async def test_the_session_says_who_it_is_and_how_to_look(laptop: Browser, family: Family) -> None:
    """Covers: KAL-SPA-001"""
    laptop.bucket.update({"language": "pl", "dark_mode": True, "sidebar_mini": True})
    response = await laptop.http.get(SESSION)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body: dict[str, Any] = response.json()
    token = body.pop("csrf_token")
    assert (len(token), token == laptop.session_id) == (64, False)
    assert body == {
        "member_user_id": family.member.user_id,
        "username": "jan@example.com",
        "family_id": family.member.tenant_id,
        "language": "pl",
        "currency": "PLN",
        "dark_mode": True,
        "sidebar_mini": True,
        "accounts_group_by": "type",
        "accounts_collapsed": [],
        "payee_dedupe_max_distance": 2,
        "housekeeping_duplicate_days": 365,
        "payment_calendar_overdue_days": 30,
        "subscriptions_detector_days": 730,
        "transactions_page_size": 50,
        "transactions_grouping": "none",
        "transactions_upcoming_days": 7,
        "week_start_mode": "iso_monday",
        "default_account_id": None,
        "import_skip_duplicates_default": True,
        "transfer_pairing_days": 3,
        "transfer_amount_tolerance": "0.01",
        "budget_month_start_day": 1,
        "auto_post_due_on_startup": False,
        "payee_automerge_enabled": False,
        "payee_automerge_threshold": 0.92,
        "demo_banner": False,
        # As the sign-in stamped it for this member, and the test app serves its docs.
        "instance_admin": True,
        "api_docs": True,
        "locked": False,
        # The test registry encrypts; the instance keeps the default member limit.
        "encryption": True,
        "household_max_members": 10,
    }


async def test_a_browser_with_no_preferences_gets_the_defaults(laptop: Browser) -> None:
    """Covers: KAL-SPA-001"""
    body = (await laptop.http.get(SESSION)).json()
    assert (body["language"], body["dark_mode"], body["sidebar_mini"]) == ("en", False, False)


@pytest.mark.parametrize(
    ("stored", "given"),
    [(1, 1), (5, 5), (4.0, 4), ("3", 3), (0, 1), (9, 5), (None, 2), ("near", 2), (float("inf"), 2)],
)
async def test_the_distance_of_look_alike_payees_is_cleaned_up(
    laptop: Browser, stored: object, given: int
) -> None:
    """Covers: KAL-PAY-012 — whatever this browser had stored."""
    laptop.bucket["payee_dedupe_max_distance"] = stored
    body = (await laptop.http.get(SESSION)).json()
    assert body["payee_dedupe_max_distance"] == given


@pytest.mark.parametrize(
    ("stored", "given"),
    [
        ({}, (True, 3, "0.01")),
        (
            {
                "import_skip_duplicates_default": False,
                "transfer_pairing_days": 7,
                "transfer_amount_tolerance": "2.50",
            },
            (False, 7, "2.50"),
        ),
        ({"transfer_pairing_days": "45", "transfer_amount_tolerance": 250}, (True, 30, "100")),
        ({"transfer_pairing_days": -2, "transfer_amount_tolerance": "-1"}, (True, 0, "0")),
        ({"transfer_pairing_days": "dużo", "transfer_amount_tolerance": "NaN"}, (True, 3, "0.01")),
    ],
)
async def test_the_session_answers_the_import_preferences_settings_keeps(
    laptop: Browser, stored: dict[str, object], given: tuple[bool, int, str]
) -> None:
    """Read only: Settings writes them; the import page reads them here."""
    laptop.bucket.update(stored)
    body = (await laptop.http.get(SESSION)).json()
    assert (
        body["import_skip_duplicates_default"],
        body["transfer_pairing_days"],
        body["transfer_amount_tolerance"],
    ) == given


@pytest.mark.parametrize(
    ("stored", "given"),
    [("EUR", "EUR"), ("PLN", "PLN"), ("XYZ", "PLN"), ("eur", "PLN"), (None, "PLN"), (5, "PLN")],
)
async def test_the_currency_of_the_reports_is_one_settings_offers(
    laptop: Browser, stored: object, given: str
) -> None:
    """Covers: KAL-RPT-014 — whatever this browser had stored, the reports name a currency."""
    laptop.bucket["currency"] = stored
    body = (await laptop.http.get(SESSION)).json()
    assert body["currency"] == given


@pytest.mark.parametrize(
    ("stored", "given"),
    [(0, 365), (None, 365), (-5, 365), ("soon", 365), (30, 30), (90.0, 90), (99999, 1825)],
)
async def test_the_window_for_duplicates_is_cleaned_up(
    laptop: Browser, stored: object, given: int
) -> None:
    """Covers: KAL-DUP-004 — zero has always meant the default of a year."""
    laptop.bucket["housekeeping_duplicate_days"] = stored
    body = (await laptop.http.get(SESSION)).json()
    assert body["housekeeping_duplicate_days"] == given


async def test_nobody_signed_in_gets_no_session(world: World) -> None:
    """Covers: KAL-SPA-004"""
    response = await world.new_browser().http.get(SESSION)
    assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")
