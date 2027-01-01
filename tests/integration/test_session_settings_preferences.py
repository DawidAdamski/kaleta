# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings' General, Appearance and Features tabs through the session API.

Through the real session middleware (``tests.integration.browser_sessions``). The
values live under the keys Settings (NiceGUI) wrote, so the tests read the browser's
storage bucket as Settings did.

Covers: KAL-SET-025, KAL-PID-010, KAL-PID-014
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from kaleta.auth.wizard_preferences import WizardPreferences
from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from tests.integration.browser_sessions import SAME_ORIGIN, SESSION, Browser, Family, World

PAYEES = "/api/v1/payees/"
SCAN = "/api/v1/payees/merges/scan"
RESET = f"{SESSION}/getting-started/reset"
DISMISS = "/api/v1/wizard/dismissals/no_budget"


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


async def _save(browser: Browser, body: object) -> httpx.Response:
    return await browser.http.patch(SESSION, json=body, headers=await browser.proof())


async def _session(browser: Browser) -> dict[str, Any]:
    response = await browser.http.get(SESSION)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# ── Reading and saving the preferences ───────────────────────────────────────


async def test_a_browser_that_chose_nothing_gets_the_defaults(laptop: Browser) -> None:
    body = await _session(laptop)
    assert {
        key: body[key]
        for key in (
            "budget_month_start_day",
            "auto_post_due_on_startup",
            "payee_automerge_enabled",
            "payee_automerge_threshold",
        )
    } == {
        "budget_month_start_day": 1,
        "auto_post_due_on_startup": False,
        "payee_automerge_enabled": False,
        "payee_automerge_threshold": 0.92,
    }


async def test_what_the_tabs_save_is_kept_under_settings_keys(laptop: Browser) -> None:
    """Covers: KAL-SET-025 — in the types Settings always kept."""
    body = {
        "language": "pl",
        "currency": "EUR",
        "budget_month_start_day": 25,
        "payee_dedupe_max_distance": 3,
        "housekeeping_duplicate_days": 90,
        "subscriptions_detector_days": 365,
        "payment_calendar_overdue_days": 14,
        "auto_post_due_on_startup": True,
        "import_skip_duplicates_default": False,
        "transfer_pairing_days": 5,
        "transfer_amount_tolerance": "1.5",
        "payee_automerge_enabled": True,
        "payee_automerge_threshold": 0.876,
    }
    response = await _save(laptop, body)
    assert response.status_code == 204, response.text

    stored = {key: laptop.bucket[key] for key in body}
    assert stored == {
        **body,
        "transfer_amount_tolerance": "1.50",
        "payee_automerge_threshold": 0.88,
    }
    answered = await _session(laptop)
    assert {key: answered[key] for key in body} == {
        **body,
        "transfer_amount_tolerance": "1.50",
        "payee_automerge_threshold": 0.88,
    }


async def test_a_stored_threshold_out_of_range_reads_as_the_nearest(laptop: Browser) -> None:
    laptop.bucket.update(payee_automerge_threshold=0.5, budget_month_start_day=31)
    body = await _session(laptop)
    assert (body["payee_automerge_threshold"], body["budget_month_start_day"]) == (0.8, 28)
    laptop.bucket["payee_automerge_threshold"] = "much"
    assert (await _session(laptop))["payee_automerge_threshold"] == 0.92


@pytest.mark.parametrize(
    "body",
    [
        {"language": "xx"},
        {"currency": "XYZ"},
        {"budget_month_start_day": 0},
        {"budget_month_start_day": 29},
        {"budget_month_start_day": True},
        {"payee_dedupe_max_distance": 6},
        {"housekeeping_duplicate_days": 29},
        {"subscriptions_detector_days": 1826},
        {"payment_calendar_overdue_days": 0},
        {"payment_calendar_overdue_days": "30"},
        {"transfer_pairing_days": 31},
        {"transfer_amount_tolerance": "100.01"},
        {"transfer_amount_tolerance": "0.005"},
        {"payee_automerge_threshold": 0.79},
        {"payee_automerge_threshold": 1},
        {"payee_automerge_enabled": "yes"},
        {"language": "pl", "currency": "XYZ"},
    ],
)
async def test_a_preference_not_on_offer_is_refused_and_nothing_is_kept(
    laptop: Browser, body: dict[str, Any]
) -> None:
    before = dict(laptop.bucket)
    response = await _save(laptop, body)
    assert response.status_code == 422, response.text
    assert dict(laptop.bucket) == before


async def test_an_unknown_language_is_named_at_its_field(laptop: Browser) -> None:
    response = await _save(laptop, {"language": "xx"})
    error = response.json()["error"]
    assert (error["message_key"], error["field"]) == (
        "errors.session.unknown_language",
        "language",
    )


async def test_without_the_csrf_token_nothing_is_kept(laptop: Browser) -> None:
    before = dict(laptop.bucket)
    response = await laptop.http.patch(SESSION, json={"currency": "EUR"}, headers=SAME_ORIGIN)
    assert (response.status_code, response.json()["error"]["code"]) == (403, "csrf_failed")
    assert dict(laptop.bucket) == before


# ── Getting started ──────────────────────────────────────────────────────────


async def _dismissed(family: Family) -> frozenset[str]:
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            return await WizardPreferences(session, family.member.user_id).dismissed()


async def test_the_reset_brings_back_dismissed_suggestions_and_opens_setup(
    laptop: Browser, family: Family
) -> None:
    dismissed = await laptop.http.put(DISMISS, headers=await laptop.proof())
    assert dismissed.status_code == 204, dismissed.text
    assert await _dismissed(family) == {"no_budget"}
    laptop.bucket["wizard_onboarding_open"] = False

    response = await laptop.http.post(RESET, headers=await laptop.proof())

    assert response.status_code == 204, response.text
    assert laptop.bucket["wizard_onboarding_open"] is True
    assert await _dismissed(family) == frozenset()


@pytest.mark.parametrize("path", [RESET, SCAN])
async def test_a_bearer_token_cannot_reset_or_scan(
    laptop: Browser, family: Family, path: str
) -> None:
    """The preferences belong to a browser; a script has none."""
    bearer = {"Authorization": f"Bearer {await family.bearer_token()}"}
    response = await laptop.http.post(path, headers=bearer)
    assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthorized")


@pytest.mark.parametrize("path", [RESET, SCAN])
async def test_a_browser_that_never_signed_in_cannot_reset_or_scan(world: World, path: str) -> None:
    stranger = world.new_browser()
    response = await stranger.http.post(path, headers=SAME_ORIGIN)
    assert response.status_code in (401, 403)
    assert response.json()["error"]["code"] in ("unauthorized", "csrf_failed")


# ── The merge scan ───────────────────────────────────────────────────────────


async def _seed_pairs(browser: Browser) -> None:
    for name in (
        "Rossmann Drogeria 12",
        "Rossmann Drogeria 13",
        "Decathlon Sport 1234",
        "Decathlon Sport 1987",
    ):
        made = await browser.http.post(PAYEES, json={"name": name}, headers=await browser.proof())
        assert made.status_code == 201, made.text


async def _payee_names(browser: Browser) -> list[str]:
    response = await browser.http.get(PAYEES)
    return sorted(payee["name"] for payee in response.json())


async def test_with_auto_merge_off_the_scan_only_proposes(laptop: Browser) -> None:
    """Covers: KAL-PID-010"""
    await _seed_pairs(laptop)
    response = await laptop.http.post(SCAN, headers=await laptop.proof())
    assert response.status_code == 200, response.text
    assert response.json() == {"merged": 0, "proposals": 2}
    assert len(await _payee_names(laptop)) == 4


async def test_with_auto_merge_on_the_scan_merges_at_the_stored_threshold(
    laptop: Browser,
) -> None:
    """Covers: KAL-PID-014"""
    await _seed_pairs(laptop)
    on = {"payee_automerge_enabled": True, "payee_automerge_threshold": 0.92}
    assert (await _save(laptop, on)).status_code == 204

    response = await laptop.http.post(SCAN, headers=await laptop.proof())

    assert response.json() == {"merged": 1, "proposals": 1}
    assert await _payee_names(laptop) == [
        "Decathlon Sport 1234",
        "Decathlon Sport 1987",
        "Rossmann Drogeria 12",
    ]


async def test_the_scan_without_the_csrf_token_merges_nothing(laptop: Browser) -> None:
    await _seed_pairs(laptop)
    laptop.bucket.update(payee_automerge_enabled=True, payee_automerge_threshold=0.80)
    response = await laptop.http.post(SCAN, headers=SAME_ORIGIN)
    assert response.status_code == 403
    assert len(await _payee_names(laptop)) == 4


async def test_the_scan_stays_in_the_browsers_own_family(world: World, laptop: Browser) -> None:
    """A neighbour's payees are not scanned, merged or counted."""
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    await _seed_pairs(neighbour)
    laptop.bucket.update(payee_automerge_enabled=True, payee_automerge_threshold=0.80)

    response = await laptop.http.post(SCAN, headers=await laptop.proof())

    assert response.json() == {"merged": 0, "proposals": 0}
    assert len(await _payee_names(neighbour)) == 4
