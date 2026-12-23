# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the Forecast page shows in a browser, kept with its session.

Through the real session middleware (``tests.integration.browser_sessions``). The
values live under the keys the NiceGUI page wrote, so what a member chose there
reads the same here, what-ifs included.

Covers: KAL-FCT-010, KAL-FCT-011
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from tests.integration.browser_sessions import ACCOUNTS, Browser, Family, World
from tests.integration.conftest import ACCOUNT_PAYLOAD

SETTINGS = "/api/v1/forecast/settings"
SCENARIOS = "/api/v1/forecast/scenarios"
VIEW = "/api/v1/forecast/view"
DEFAULTS = {"account_id": None, "horizon_days": 60, "preset": "baseline", "scenarios": []}
BONUS = {"label": "Premia", "date": "2026-10-01", "amount": "6000.00"}


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


async def _add_account(browser: Browser, name: str) -> int:
    response = await browser.http.post(
        ACCOUNTS, json={**ACCOUNT_PAYLOAD, "name": name}, headers=await browser.proof()
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def _settings(browser: Browser) -> dict[str, Any]:
    response = await browser.http.get(SETTINGS)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def _put(browser: Browser, body: object) -> httpx.Response:
    return await browser.http.put(SETTINGS, json=body, headers=await browser.proof())


async def test_a_browser_that_chose_nothing_gets_the_defaults(laptop: Browser) -> None:
    """Covers: KAL-FCT-010"""
    await _add_account(laptop, "mBank")
    await _add_account(laptop, "Alior")
    body = await _settings(laptop)
    assert [a["name"] for a in body["accounts"]] == ["Alior", "mBank"]
    assert body["horizons"] == [30, 60, 90]
    assert body["forecaster_model"] in {"prophet", "naive"}
    assert body["settings"] == DEFAULTS


async def test_what_the_old_page_stored_reads_the_same(laptop: Browser) -> None:
    """Covers: KAL-FCT-011 — the what-ifs survive the move; what cannot be read goes."""
    account = await _add_account(laptop, "mBank")
    laptop.bucket.update(
        {
            "forecast_account": str(account),
            "forecast_horizon": 90,
            "forecast_preset": "optimistic",
            "forecast_scenarios": [
                {"label": "Premia", "date": "2026-10-01", "amount": 6000.0},
                {"label": "", "date": "2026-10-02", "amount": 1.0},
                {"label": "Opony", "date": "jutro", "amount": -2400.0},
                {"label": "Opony", "date": "2026-10-15", "amount": "nan"},
                "Premia",
                {"label": "Wymiana opon", "date": "2026-10-15", "amount": -2400},
            ],
        }
    )
    assert (await _settings(laptop))["settings"] == {
        "account_id": account,
        "horizon_days": 90,
        "preset": "optimistic",
        "scenarios": [
            BONUS,
            {"label": "Wymiana opon", "date": "2026-10-15", "amount": "-2400.00"},
        ],
    }


@pytest.mark.parametrize(
    "stored",
    [
        {"forecast_account": "all", "forecast_horizon": 45, "forecast_preset": "wild"},
        {"forecast_account": 999999, "forecast_horizon": "x", "forecast_scenarios": "Premia"},
        {"forecast_account": True, "forecast_horizon": None, "forecast_preset": None},
    ],
)
async def test_what_is_not_on_offer_reads_as_the_default(
    laptop: Browser, stored: dict[str, object]
) -> None:
    """Covers: KAL-FCT-010"""
    laptop.bucket.update(stored)
    assert (await _settings(laptop))["settings"] == DEFAULTS


async def test_saved_settings_come_back(laptop: Browser) -> None:
    """Covers: KAL-FCT-010"""
    account = await _add_account(laptop, "mBank")
    chosen = {"account_id": account, "horizon_days": 30, "preset": "conservative"}
    response = await _put(laptop, {**chosen, "scenarios": [BONUS]})
    assert response.status_code == 204, response.text
    assert (await _settings(laptop))["settings"] == {**chosen, "scenarios": [BONUS]}
    assert laptop.bucket["forecast_account"] == account

    assert (await _put(laptop, DEFAULTS)).status_code == 204
    assert laptop.bucket["forecast_account"] == "all"
    assert (await _settings(laptop))["settings"] == DEFAULTS


async def test_another_familys_account_is_404_and_nothing_is_kept(
    world: World, laptop: Browser
) -> None:
    """Covers: KAL-FCT-010"""
    theirs = world.new_browser()
    await theirs.sign_in(world.nowakowie)
    # Ids are counted per family: theirs is the third, and this family has one.
    for name in ("Gotówka", "Oszczędności", "Konto Nowaków"):
        their_account = await _add_account(theirs, name)
    await _add_account(laptop, "mBank")

    refused = await _put(laptop, {**DEFAULTS, "account_id": their_account, "horizon_days": 90})
    assert (refused.status_code, refused.json()["error"]["field"]) == (404, "account_id")
    assert (await _settings(laptop))["settings"] == DEFAULTS

    view = await laptop.http.post(
        VIEW, json={"account_id": their_account}, headers=await laptop.proof()
    )
    assert view.status_code == 404


async def test_a_what_if_is_added_and_refused_at_its_field(laptop: Browser) -> None:
    """Covers: KAL-FCT-011"""
    added = await laptop.http.post(SCENARIOS, json=BONUS, headers=await laptop.proof())
    assert added.status_code == 201, added.text
    assert added.json()["scenarios"] == [BONUS]

    for field, bad in (("label", "  "), ("date", "2026-02-30"), ("amount", "sześć")):
        response = await laptop.http.post(
            SCENARIOS, json={**BONUS, field: bad}, headers=await laptop.proof()
        )
        error = response.json()["error"]
        assert (response.status_code, error["field"]) == (422, field), response.text
        assert error["message_key"].startswith("errors.field."), error
    assert (await _settings(laptop))["settings"]["scenarios"] == [BONUS]


async def test_no_more_than_fifty_what_ifs(laptop: Browser) -> None:
    """Covers: KAL-FCT-011"""
    assert (await _put(laptop, {**DEFAULTS, "scenarios": [BONUS] * 50})).status_code == 204
    response = await laptop.http.post(SCENARIOS, json=BONUS, headers=await laptop.proof())
    error = response.json()["error"]
    assert (response.status_code, error["message_key"]) == (422, "forecast.scenarios_full")
    assert len((await _settings(laptop))["settings"]["scenarios"]) == 50


async def test_a_bearer_token_has_no_forecast_settings(laptop: Browser, family: Family) -> None:
    """Covers: KAL-FCT-010 — the settings belong to a browser."""
    headers = {"Authorization": f"Bearer {await family.bearer_token()}"}
    assert (await laptop.http.get(SETTINGS, headers=headers)).status_code == 401
    put = await laptop.http.put(SETTINGS, json=DEFAULTS, headers=headers)
    post = await laptop.http.post(SCENARIOS, json=BONUS, headers=headers)
    assert (put.status_code, post.status_code) == (401, 401)


async def test_without_a_session_nothing_is_answered(world: World) -> None:
    """Covers: KAL-FCT-010"""
    stranger = world.new_browser()
    assert (await stranger.http.get(SETTINGS)).status_code == 401
    assert (await stranger.http.put(SETTINGS, json=DEFAULTS)).status_code == 401
    assert (await stranger.http.post(SCENARIOS, json=BONUS)).status_code == 401
