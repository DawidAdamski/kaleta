# SPDX-License-Identifier: AGPL-3.0-or-later
"""How the ledger opens and where a new transaction starts, through the session API.

Through the real session middleware (``tests.integration.browser_sessions``). The
values live under the keys Settings (NiceGUI) writes, so the tests read and write
the browser's storage bucket as Settings does.

Covers: KAL-SET-034, KAL-SET-035, KAL-QIK-004, KAL-QIK-005
"""

from __future__ import annotations

import datetime
from typing import Any

import httpx
import pytest

from kaleta.crypto import key_ring
from tests.integration.browser_sessions import ACCOUNTS, SESSION, Browser, Family, World
from tests.integration.conftest import ACCOUNT_PAYLOAD

NEW_TRANSACTION = f"{SESSION}/new-transaction"
LEDGER_KEYS = (
    "transactions_page_size",
    "transactions_grouping",
    "transactions_upcoming_days",
    "week_start_mode",
    "default_account_id",
)


@pytest.fixture
def family(world: World) -> Family:
    return world.kowalscy


@pytest.fixture
async def laptop(world: World, family: Family) -> Browser:
    """Signed in to ``family`` and unlocked."""
    signed_in = world.new_browser()
    await signed_in.sign_in(family)
    return signed_in


async def _ledger(browser: Browser) -> dict[str, Any]:
    response = await browser.http.get(SESSION)
    assert response.status_code == 200, response.text
    body = response.json()
    return {key: body[key] for key in LEDGER_KEYS}


async def _save(browser: Browser, body: object) -> httpx.Response:
    return await browser.http.patch(SESSION, json=body, headers=await browser.proof())


async def _add_account(browser: Browser, name: str) -> int:
    response = await browser.http.post(
        ACCOUNTS, json={**ACCOUNT_PAYLOAD, "name": name}, headers=await browser.proof()
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def _starts(browser: Browser) -> tuple[int | None, str]:
    response = await browser.http.get(NEW_TRANSACTION)
    assert response.status_code == 200, response.text
    body = response.json()
    return body["account_id"], body["date"]


async def _remember(browser: Browser, body: object) -> httpx.Response:
    return await browser.http.put(NEW_TRANSACTION, json=body, headers=await browser.proof())


# ── How the ledger opens ─────────────────────────────────────────────────────


async def test_a_browser_that_chose_nothing_gets_the_defaults(laptop: Browser) -> None:
    """Covers: KAL-SET-034"""
    assert await _ledger(laptop) == {
        "transactions_page_size": 50,
        "transactions_grouping": "none",
        "transactions_upcoming_days": 7,
        "week_start_mode": "iso_monday",
        "default_account_id": None,
    }


async def test_what_settings_stored_reads_the_same(laptop: Browser) -> None:
    """Covers: KAL-SET-034 — the values as NiceGUI's Settings (now deleted) wrote them."""
    laptop.bucket.update(
        {
            "transactions_page_size": 200,
            "transactions_grouping": "month",
            "transactions_upcoming_days": 30,
            "week_start_mode": "month_day_1",
            "default_account_id": 3,
        }
    )
    assert await _ledger(laptop) == {
        "transactions_page_size": 200,
        "transactions_grouping": "month",
        "transactions_upcoming_days": 30,
        "week_start_mode": "month_day_1",
        "default_account_id": 3,
    }


@pytest.mark.parametrize(
    "stored",
    [
        {
            "transactions_page_size": 25,
            "transactions_grouping": "year",
            "transactions_upcoming_days": 14,
            "week_start_mode": "sunday",
            "default_account_id": "none",
        },
        {
            "transactions_page_size": "lots",
            "transactions_grouping": ["week"],
            "transactions_upcoming_days": True,
            "week_start_mode": 1,
            "default_account_id": 0,
        },
    ],
)
async def test_what_is_not_on_offer_reads_as_the_default(
    laptop: Browser, stored: dict[str, Any]
) -> None:
    """Covers: KAL-SET-034 — an older version, or a hand edit, does no harm."""
    laptop.bucket.update(stored)
    assert await _ledger(laptop) == {
        "transactions_page_size": 50,
        "transactions_grouping": "none",
        "transactions_upcoming_days": 7,
        "week_start_mode": "iso_monday",
        "default_account_id": None,
    }


async def test_what_a_page_saves_settings_reads(laptop: Browser) -> None:
    """Covers: KAL-SET-034 — under Settings' keys, in Settings' types."""
    account_id = await _add_account(laptop, "mBank")
    laptop.bucket["dark_mode"] = True
    body = {
        "transactions_page_size": 100,
        "transactions_grouping": "week",
        "transactions_upcoming_days": 0,
        "week_start_mode": "month_day_1",
        "default_account_id": account_id,
    }
    assert (await _save(laptop, body)).status_code == 204

    assert {key: laptop.bucket[key] for key in LEDGER_KEYS} == body
    assert await _ledger(laptop) == body
    assert laptop.bucket["dark_mode"] is True


async def test_a_field_left_out_stays_and_a_null_default_account_is_forgotten(
    laptop: Browser,
) -> None:
    """Covers: KAL-SET-034 — as Settings' "none" forgets it."""
    account_id = await _add_account(laptop, "mBank")
    first = {"transactions_page_size": 500, "default_account_id": account_id}
    assert (await _save(laptop, first)).status_code == 204

    assert (await _save(laptop, {"transactions_grouping": "month"})).status_code == 204
    after_one = await _ledger(laptop)
    assert (after_one["transactions_page_size"], after_one["default_account_id"]) == (
        500,
        account_id,
    )

    assert (await _save(laptop, {"transactions_page_size": None})).status_code == 204
    assert (await _ledger(laptop))["transactions_page_size"] == 500

    assert (await _save(laptop, {"default_account_id": None})).status_code == 204
    assert "default_account_id" not in laptop.bucket
    assert (await _ledger(laptop))["default_account_id"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"transactions_page_size": 25},
        {"transactions_page_size": "50"},
        {"transactions_page_size": True},
        {"transactions_grouping": "year"},
        {"transactions_grouping": "Week"},
        {"transactions_upcoming_days": 14},
        {"transactions_upcoming_days": False},
        {"week_start_mode": "sunday"},
        {"default_account_id": "1"},
        {"default_account_id": 0},
        {"default_account_id": 2**31},
        {"transactions_page_size": 100, "transactions_grouping": "year"},
    ],
)
async def test_a_preference_not_on_offer_is_refused_and_nothing_is_kept(
    laptop: Browser, body: dict[str, Any]
) -> None:
    """Covers: KAL-SET-035"""
    before = dict(laptop.bucket)
    response = await _save(laptop, body)
    assert response.status_code == 422, response.text
    assert dict(laptop.bucket) == before


async def test_an_account_of_another_family_is_refused_and_nothing_is_kept(
    world: World, laptop: Browser
) -> None:
    """Covers: KAL-SET-035 — ids are numbered per family, so id 2 exists only there."""
    await _add_account(laptop, "mBank")
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    await _add_account(neighbour, "Alior")
    assert await _add_account(neighbour, "Revolut") == 2

    before = dict(laptop.bucket)
    response = await _save(laptop, {"transactions_page_size": 200, "default_account_id": 2})
    assert response.status_code == 404
    error = response.json()["error"]
    assert (error["message"], error["message_key"], error["field"]) == (
        "Account 2 not found.",
        "errors.transaction.account_not_found",
        "default_account_id",
    )
    assert dict(laptop.bucket) == before


async def test_the_ledger_preferences_can_change_while_the_data_is_locked(
    laptop: Browser,
) -> None:
    """Covers: KAL-SET-034 — as the rest of the look does."""
    key_ring.lock(laptop.session_id)
    assert (await _save(laptop, {"transactions_grouping": "week"})).status_code == 204
    assert laptop.bucket["transactions_grouping"] == "week"


# ── Where a new transaction starts ───────────────────────────────────────────


async def test_a_new_transaction_starts_where_the_last_one_was_saved(laptop: Browser) -> None:
    """Covers: KAL-QIK-004"""
    alior = await _add_account(laptop, "Alior")
    mbank = await _add_account(laptop, "mBank")
    assert (await _save(laptop, {"default_account_id": mbank})).status_code == 204
    today = datetime.date.today()

    assert await _starts(laptop) == (mbank, today.isoformat())

    saved = await _remember(laptop, {"account_id": alior, "date": "2026-07-05"})
    assert saved.status_code == 204, saved.text
    assert laptop.bucket["quick_entry_context"] == {
        "account_id": alior,
        "date": "2026-07-05",
        "saved_on": today.isoformat(),
    }
    assert await _starts(laptop) == (alior, "2026-07-05")

    yesterday = (today - datetime.timedelta(days=1)).isoformat()
    laptop.bucket["quick_entry_context"] = {**laptop.bucket["quick_entry_context"]} | {
        "saved_on": yesterday
    }
    assert await _starts(laptop) == (alior, today.isoformat())


async def test_without_a_remembered_or_default_account_the_first_by_name_is_taken(
    laptop: Browser,
) -> None:
    """Covers: KAL-QIK-005"""
    today = datetime.date.today().isoformat()
    assert await _starts(laptop) == (None, today)

    zloty = await _add_account(laptop, "Złota karta")
    bank = await _add_account(laptop, "Bank Pocztowy")
    assert await _starts(laptop) == (bank, today)

    gone = await _add_account(laptop, "Old savings")
    assert (await _remember(laptop, {"account_id": gone, "date": today})).status_code == 204
    laptop.bucket["default_account_id"] = zloty
    deleted = await laptop.http.delete(f"{ACCOUNTS}{gone}", headers=await laptop.proof())
    assert deleted.status_code == 204
    assert await _starts(laptop) == (zloty, today)

    del laptop.bucket["default_account_id"]
    assert await _starts(laptop) == (bank, today)


async def test_remembering_an_account_of_another_family_is_refused(
    world: World, laptop: Browser
) -> None:
    """Covers: KAL-QIK-005"""
    await _add_account(laptop, "mBank")
    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    await _add_account(neighbour, "Alior")
    await _add_account(neighbour, "Revolut")

    response = await _remember(laptop, {"account_id": 2, "date": "2026-07-05"})
    assert response.status_code == 404
    assert response.json()["error"]["field"] == "account_id"
    assert "quick_entry_context" not in laptop.bucket


@pytest.mark.parametrize(
    "body",
    [
        {"account_id": 1},
        {"date": "2026-07-05"},
        {"account_id": "1", "date": "2026-07-05"},
        {"account_id": 1, "date": "05.07.2026"},
        {"account_id": 1, "date": "2026-07-05", "saved_on": "2026-07-05"},
    ],
)
async def test_a_malformed_save_is_refused(laptop: Browser, body: dict[str, Any]) -> None:
    """Covers: KAL-QIK-005"""
    await _add_account(laptop, "mBank")
    assert (await _remember(laptop, body)).status_code == 422
    assert "quick_entry_context" not in laptop.bucket


async def test_where_a_new_transaction_starts_needs_the_unlocked_data(laptop: Browser) -> None:
    """Covers: KAL-QIK-004 — the accounts are ordered by their encrypted names."""
    await _add_account(laptop, "mBank")
    key_ring.lock(laptop.session_id)
    response = await laptop.http.get(NEW_TRANSACTION)
    assert (response.status_code, response.json()["error"]["code"]) == (423, "tenant_locked")


async def test_a_bearer_token_has_no_add_form(laptop: Browser, family: Family) -> None:
    """Covers: KAL-QIK-004 — the remembered save belongs to a browser."""
    headers = {"Authorization": f"Bearer {await family.bearer_token()}"}
    assert (await laptop.http.get(NEW_TRANSACTION, headers=headers)).status_code == 401


async def test_without_a_session_nothing_is_answered(world: World) -> None:
    """Covers: KAL-QIK-004"""
    stranger = world.new_browser()
    assert (await stranger.http.get(NEW_TRANSACTION)).status_code == 401
    put = await stranger.http.put(NEW_TRANSACTION, json={"account_id": 1, "date": "2026-07-05"})
    assert put.status_code == 401
