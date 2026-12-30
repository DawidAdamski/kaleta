# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/wizard`` gives the Financial Wizard's hub, and what it keeps per browser.

Covers: KAL-SET-001, KAL-SET-002, KAL-SET-005, KAL-SET-007, KAL-SET-008,
KAL-SET-009, KAL-SET-010, KAL-SET-012, KAL-WAC-006, KAL-WAC-007, KAL-ONB-001,
KAL-ONB-002, KAL-DSH-018

Dismissals belong to the member (``member_preferences``), the Setup section's
state to the browser's session storage; both are written from a browser session
only, so those tests go through real ones (``tests.integration.browser_sessions``).
"""

from __future__ import annotations

import datetime
from typing import Any

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.transaction import Transaction
from tests.integration.browser_sessions import Browser, World
from tests.integration.conftest import (
    create_account,
    create_category,
    create_institution,
    transaction_payload,
)

HUB = "/api/v1/wizard/hub"
DISMISSALS = "/api/v1/wizard/dismissals"
SETUP_SECTION = "/api/v1/wizard/setup-section"


def _steps(body: dict[str, Any]) -> dict[str, bool]:
    return {step["key"]: step["done"] for step in body["setup"]["steps"]}


async def _finish_setup(client: AsyncClient, *, transactions: int = 1) -> int:
    """An institution, an account, both kinds of category and ``transactions`` rows."""
    institution = await create_institution(client, name="Bank Łąka")
    account = await create_account(client, name="Konto", institution_id=institution["id"])
    food = await create_category(client, name="Jedzenie")
    await create_category(client, name="Pensja", type="income")
    for index in range(transactions):
        response = await client.post(
            "/api/v1/transactions/",
            json=transaction_payload(account["id"], food["id"], description=f"Zakupy {index}"),
        )
        assert response.status_code == 201, response.text
    return int(account["id"])


async def _uncategorise_all(session: AsyncSession) -> None:
    """What an import leaves and a form refuses: expenses without a category."""
    await session.execute(update(Transaction).values(category_id=None))
    await session.commit()


# ── Setup ────────────────────────────────────────────────────────────────────


async def test_a_fresh_ledger_opens_setup_with_four_steps_pending(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-SET-001, KAL-ONB-001"""
    body = (await api_client.get(HUB)).json()

    assert _steps(body) == {
        "institution": False,
        "account": False,
        "categories": False,
        "import": False,
    }
    assert body["setup"]["all_done"] is False
    assert body["setup_open"] is True
    assert body["suggestion"] is None
    assert body["waiting"] == 0


async def test_setup_resumes_where_it_stopped(api_client: AsyncClient) -> None:
    """Covers: KAL-SET-012, KAL-ONB-002"""
    institution = await create_institution(api_client, name="Bank Łąka")
    await create_account(api_client, name="Konto", institution_id=institution["id"])

    body = (await api_client.get(HUB)).json()

    assert _steps(body) == {
        "institution": True,
        "account": True,
        "categories": False,
        "import": False,
    }
    assert (body["setup"]["institutions"], body["setup"]["accounts"]) == (1, 1)


async def test_categories_need_an_expense_and_an_income_one(api_client: AsyncClient) -> None:
    """Covers: KAL-SET-005"""
    await create_category(api_client, name="Jedzenie")
    assert _steps((await api_client.get(HUB)).json())["categories"] is False

    await create_category(api_client, name="Pensja", type="income")
    body = (await api_client.get(HUB)).json()

    assert _steps(body)["categories"] is True
    assert (body["setup"]["expense_categories"], body["setup"]["income_categories"]) == (1, 1)


async def test_a_finished_setup_closes_the_section(api_client: AsyncClient) -> None:
    """Covers: KAL-SET-002"""
    await _finish_setup(api_client)

    body = (await api_client.get(HUB)).json()

    assert body["setup"]["all_done"] is True
    assert body["setup_open"] is False
    assert body["setup"]["transactions"] == 1


# ── The suggestion ───────────────────────────────────────────────────────────


async def test_the_suggestion_waits_until_setup_is_done(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-SET-008"""
    account = await create_account(api_client, name="Konto")
    food = await create_category(api_client, name="Jedzenie")
    for index in range(6):
        await api_client.post(
            "/api/v1/transactions/",
            json=transaction_payload(account["id"], food["id"], description=f"Zakupy {index}"),
        )
    await _uncategorise_all(session)

    pending = (await api_client.get(HUB)).json()
    assert pending["suggestion"] is None

    await create_institution(api_client, name="Bank Łąka")
    await create_category(api_client, name="Pensja", type="income")
    done = (await api_client.get(HUB)).json()

    assert done["suggestion"]["key"] == "uncategorised"
    assert done["suggestion"]["title_key"] == "wizard.mentor_uncategorised_title"
    assert done["suggestion"]["params"] == {"count": 6}
    assert done["suggestion"]["cta_url"] == "/transactions"


async def test_dismissing_shows_the_next_and_counts_only_the_waiting(
    world: World,
) -> None:
    """Covers: KAL-SET-009, KAL-SET-010

    Two suggestions: an institution without a logo, and no budget this month.
    """
    laptop = await _signed_in(world)
    await _finish_setup_as(laptop)

    before = (await laptop.http.get(HUB)).json()
    assert [before["suggestion"]["key"], before["waiting"]] == ["no_budget", 2]
    assert "no_budget" not in _attention_keys(before)

    refused = await laptop.http.put(f"{DISMISSALS}/not_a_suggestion", headers=await laptop.proof())
    assert refused.status_code == 422
    dismissed = await laptop.http.put(f"{DISMISSALS}/no_budget", headers=await laptop.proof())
    assert dismissed.status_code == 204

    after = (await laptop.http.get(HUB)).json()
    assert [after["suggestion"]["key"], after["waiting"]] == ["missing_logos", 1]
    assert {"no_budget", "missing_logos"}.isdisjoint(_attention_keys(after))

    restored = await laptop.http.delete(DISMISSALS, headers=await laptop.proof())
    assert restored.status_code == 204
    assert (await laptop.http.get(HUB)).json()["waiting"] == 2


async def test_a_dismissal_follows_the_member_to_another_browser(world: World) -> None:
    """Covers: KAL-DSH-018

    Dismissed on the laptop, gone on the phone too; the other family, whose
    member has the same suggestion waiting, still sees it.
    """
    laptop = await _signed_in(world)
    await _finish_setup_as(laptop)
    dismissed = await laptop.http.put(f"{DISMISSALS}/no_budget", headers=await laptop.proof())
    assert dismissed.status_code == 204

    phone = world.new_browser()
    await phone.sign_in(world.kowalscy)
    on_the_phone = (await phone.http.get(HUB)).json()
    assert [on_the_phone["suggestion"]["key"], on_the_phone["waiting"]] == ["missing_logos", 1]
    # Nothing of it is kept in the browser any more.
    assert "wizard_mentor_dismissed" not in laptop.bucket

    neighbour = world.new_browser()
    await neighbour.sign_in(world.nowakowie)
    await _finish_setup_as(neighbour)
    assert (await neighbour.http.get(HUB)).json()["suggestion"]["key"] == "no_budget"


async def test_the_setup_section_keeps_my_choice(world: World) -> None:
    """Covers: KAL-SET-007"""
    laptop = await _signed_in(world)
    assert (await laptop.http.get(HUB)).json()["setup_open"] is True

    closed = await laptop.http.put(
        SETUP_SECTION, json={"open": False}, headers=await laptop.proof()
    )

    assert closed.status_code == 204
    assert (await laptop.http.get(HUB)).json()["setup_open"] is False
    assert laptop.bucket["wizard_onboarding_open"] is False


async def test_what_a_browser_keeps_needs_a_browser(world: World) -> None:
    """A bearer token has no session to keep a dismissal in; nobody signed in has none."""
    laptop = await _signed_in(world)
    token = await world.kowalscy.bearer_token()
    bearer = {"Authorization": f"Bearer {token}"}

    assert (await laptop.http.put(f"{DISMISSALS}/no_budget", headers=bearer)).status_code == 401
    assert (await laptop.http.get(HUB, headers=bearer)).status_code == 200

    stranger = world.new_browser()
    assert (await stranger.http.get(HUB)).status_code == 401
    assert (await stranger.http.put(SETUP_SECTION, json={"open": True})).status_code == 401


# ── Needs attention ──────────────────────────────────────────────────────────


async def test_a_fund_below_target_says_why_and_links_to_it(api_client: AsyncClient) -> None:
    """Covers: KAL-WAC-006"""
    account = await create_account(api_client, name="Oszczędności", balance="1000.00")
    fund = await api_client.post(
        "/api/v1/reserve-funds/",
        json={
            "name": "Poduszka",
            "kind": "emergency",
            "target_amount": "10000.00",
            "backing_mode": "account",
            "backing_account_id": account["id"],
        },
    )
    assert fund.status_code == 201, fund.text

    body = (await api_client.get(HUB)).json()

    (funds,) = [s for s in body["attention"] if s["section"] == "safety_funds"]
    assert funds["rows"] == [
        {
            "kind": "fund_below_target",
            "severity": "warning",
            "title_key": "wizard_actions.fund_below_target_title",
            "body_key": "wizard_actions.fund_below_target_body",
            "href": f"/wizard/safety-funds?focus={fund.json()['id']}",
            "params": {"name": "Poduszka", "pct": 10},
            "entries": [],
        }
    ]


async def test_three_renewals_due_are_one_row_with_their_names(api_client: AsyncClient) -> None:
    """Covers: KAL-WAC-007"""
    today = datetime.date.today()
    for days, name in ((2, "Netflix"), (3, "Spotify"), (4, "Siłownia")):
        response = await api_client.post(
            "/api/v1/subscriptions/",
            json={
                "name": name,
                "amount": "30.00",
                "cadence_days": 30,
                "first_seen_at": str(today - datetime.timedelta(days=90)),
                "next_expected_at": str(today - datetime.timedelta(days=days)),
            },
        )
        assert response.status_code == 201, response.text

    body = (await api_client.get(HUB)).json()

    (subscriptions,) = [s for s in body["attention"] if s["section"] == "subscriptions"]
    (row,) = [r for r in subscriptions["rows"] if r["kind"] == "subscription_renewal_due"]
    assert row["title_key"] == "wizard.attention_group_subscription_renewal_due_title"
    assert row["params"] == {"count": 3}
    assert row["href"] == "/wizard/subscriptions"
    assert sorted(e["params"]["name"] for e in row["entries"]) == [
        "Netflix",
        "Siłownia",
        "Spotify",
    ]
    assert all(e["href"].startswith("/wizard/subscriptions?focus=") for e in row["entries"])


# ── Helpers ──────────────────────────────────────────────────────────────────


async def _signed_in(world: World) -> Browser:
    laptop = world.new_browser()
    await laptop.sign_in(world.kowalscy)
    return laptop


async def _finish_setup_as(browser: Browser) -> None:
    """Setup done, with an institution that has no logo and no budget this month."""
    proof = await browser.proof()
    institution = (
        await browser.http.post(
            "/api/v1/institutions/", json={"name": "Bank Łąka", "type": "bank"}, headers=proof
        )
    ).json()
    account = (
        await browser.http.post(
            "/api/v1/accounts/",
            json={"name": "Konto", "type": "checking", "institution_id": institution["id"]},
            headers=proof,
        )
    ).json()
    food = (
        await browser.http.post(
            "/api/v1/categories/", json={"name": "Jedzenie", "type": "expense"}, headers=proof
        )
    ).json()
    await browser.http.post(
        "/api/v1/categories/", json={"name": "Pensja", "type": "income"}, headers=proof
    )
    created = await browser.http.post(
        "/api/v1/transactions/",
        json=transaction_payload(account["id"], food["id"]),
        headers=proof,
    )
    assert created.status_code == 201, created.text


def _attention_keys(body: dict[str, Any]) -> set[str]:
    """The suggestions among the attention rows, by the key of their title."""
    keys = {
        "wizard.mentor_no_budget_title": "no_budget",
        "wizard.mentor_logos_title": "missing_logos",
    }
    return {
        keys[row["title_key"]]
        for section in body["attention"]
        for row in section["rows"]
        if row["title_key"] in keys
    }
