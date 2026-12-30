# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/dashboard/...``: what the dashboard's activity cards read.

Covers: KAL-DSH-011, KAL-DSH-030, KAL-DSH-031, KAL-DSH-032, KAL-WAC-003, KAL-WAC-004

Each card has its own request. Amounts and names are the scenarios' literals.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.browser_sessions import Browser, World
from tests.integration.conftest import create_account, create_category, create_payee

D = "/api/v1/dashboard"
TODAY = datetime.date.today()
DAY = datetime.timedelta(days=1)

ROUTES = (
    "action-items",
    "budget-variance",
    "top-merchants",
    "largest-expenses",
    "upcoming-planned",
    "recent-transactions",
)


async def _book(client: AsyncClient, **fields: Any) -> int:
    body = {"description": "", "date": TODAY.isoformat(), "type": "expense"} | fields
    body["date"] = str(body["date"])
    resp = await client.post("/api/v1/transactions/", json=body)
    assert resp.status_code == 201, resp.text
    return int(resp.json()["id"])


async def _plan(client: AsyncClient, **fields: Any) -> int:
    body = {"type": "expense", "frequency": "once", "start_date": TODAY.isoformat()} | fields
    body["start_date"] = str(body["start_date"])
    resp = await client.post("/api/v1/planned-transactions/", json=body)
    assert resp.status_code == 201, resp.text
    return int(resp.json()["id"])


async def _loan(client: AsyncClient, name: str, due: datetime.date) -> None:
    resp = await client.post(
        "/api/v1/personal-loans/",
        json={
            "counterparty_name": name,
            "direction": "outgoing",
            "principal": "500.00",
            "opened_at": (TODAY - 60 * DAY).isoformat(),
            "due_at": due.isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text


# ── Needs attention ──────────────────────────────────────────────────────────


async def test_needs_attention_lists_the_most_urgent_first(api_client: AsyncClient) -> None:
    """Covers: KAL-WAC-003, KAL-WAC-004"""
    await _loan(api_client, "Soon", TODAY + 3 * DAY)
    await _loan(api_client, "Late", TODAY - DAY)

    body = (await api_client.get(f"{D}/action-items")).json()

    loans = [i for i in body["items"] if i["kind"].startswith("loan_")]
    assert [(i["kind"], i["severity"], i["params"]["name"]) for i in loans] == [
        ("loan_overdue", "danger", "Late"),
        ("loan_due_soon", "warning", "Soon"),
    ]
    assert loans[0]["title_key"] == "wizard_actions.loan_overdue_title"
    assert loans[0]["href"].startswith("/wizard/personal-loans?focus=")
    assert body["total"] == len(body["items"]) and body["more"] == 0


async def test_needs_attention_shows_twelve_and_counts_the_rest(api_client: AsyncClient) -> None:
    """Fourteen overdue loans: twelve rows, and two more."""
    for index in range(14):
        await _loan(api_client, f"Dłużnik {index:02d}", TODAY - (index + 1) * DAY)

    body = (await api_client.get(f"{D}/action-items")).json()

    assert len(body["items"]) == 12
    assert body["total"] >= 14
    assert body["more"] == body["total"] - 12


async def _signed_in_with_setup_done(world: World) -> Browser:
    """A member whose setup is done, with no budget this month: the no-budget suggestion."""
    laptop = world.new_browser()
    await laptop.sign_in(world.kowalscy)
    proof = await laptop.proof()
    institution = (
        await laptop.http.post(
            "/api/v1/institutions/", json={"name": "Bank Łąka", "type": "bank"}, headers=proof
        )
    ).json()
    account = (
        await laptop.http.post(
            "/api/v1/accounts/",
            json={"name": "Konto", "type": "checking", "institution_id": institution["id"]},
            headers=proof,
        )
    ).json()
    food = (
        await laptop.http.post(
            "/api/v1/categories/", json={"name": "Jedzenie", "type": "expense"}, headers=proof
        )
    ).json()
    await laptop.http.post(
        "/api/v1/categories/", json={"name": "Pensja", "type": "income"}, headers=proof
    )
    booked = await laptop.http.post(
        "/api/v1/transactions/",
        json={
            "account_id": account["id"],
            "category_id": food["id"],
            "amount": "12.00",
            "type": "expense",
            "date": TODAY.isoformat(),
            "description": "Bułki",
        },
        headers=proof,
    )
    assert booked.status_code == 201, booked.text
    return laptop


def _hints(body: dict[str, Any]) -> set[str]:
    return {i["title_key"] for i in body["items"] if i["kind"] == "mentor_hint"}


async def test_a_dismissed_suggestion_leaves_needs_attention(world: World) -> None:
    """Covers: KAL-WAC-004

    The dashboard leaves out what the wizard hub dismissed, through the hub's own call.
    """
    laptop = await _signed_in_with_setup_done(world)
    assert "wizard.mentor_no_budget_title" in _hints(
        (await laptop.http.get(f"{D}/action-items")).json()
    )

    dismissed = await laptop.http.put(
        "/api/v1/wizard/dismissals/no_budget", headers=await laptop.proof()
    )
    assert dismissed.status_code == 204

    after = (await laptop.http.get(f"{D}/action-items")).json()
    assert "wizard.mentor_no_budget_title" not in _hints(after)
    # A bearer token has no browser, so nothing is dismissed for it.
    token = await world.kowalscy.bearer_token()
    bearer = (
        await laptop.http.get(f"{D}/action-items", headers={"Authorization": f"Bearer {token}"})
    ).json()
    assert "wizard.mentor_no_budget_title" in _hints(bearer)


# ── Budget variances ─────────────────────────────────────────────────────────


async def test_budget_variances_list_what_went_past_its_plan(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-031, KAL-DSH-032

    277,951.37 of 200,000.00 is 139% and severe; 106% is a warning; under plan is not
    listed.
    """
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    rows: list[tuple[str, str, str]] = [
        ("Wakacje", "200000.00", "277951.37"),
        ("Paliwo", "500.00", "530.00"),
        ("Jedzenie", "1000.00", "400.00"),
    ]
    for name, plan, spent in rows:
        category = (await create_category(api_client, name=name, type="expense"))["id"]
        budget = await api_client.post(
            "/api/v1/budgets/",
            json={
                "category_id": category,
                "amount": plan,
                "month": TODAY.month,
                "year": TODAY.year,
            },
        )
        assert budget.status_code == 201, budget.text
        await _book(api_client, account_id=account, category_id=category, amount=spent)

    body = (await api_client.get(f"{D}/budget-variance")).json()

    assert [body["year"], body["month"], body["has_budgets"]] == [TODAY.year, TODAY.month, True]
    assert [
        (r["category"], r["overspend"], r["actual"], r["planned"], r["spent_pct"], r["severity"])
        for r in body["rows"]
    ] == [
        ("Wakacje", "77951.37", "277951.37", "200000.00", 139, "severe"),
        ("Paliwo", "30.00", "530.00", "500.00", 106, "warning"),
    ]
    # The phone's title, "Budgets, 2 of 3 over" (KAL-DSH-032).
    assert [body["over_count"], body["budgeted_count"]] == [2, 3]


async def test_budget_variances_list_five_at_most(api_client: AsyncClient) -> None:
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    for index in range(7):
        category = (await create_category(api_client, name=f"Kategoria {index}"))["id"]
        await api_client.post(
            "/api/v1/budgets/",
            json={
                "category_id": category,
                "amount": "100.00",
                "month": TODAY.month,
                "year": TODAY.year,
            },
        )
        await _book(
            api_client, account_id=account, category_id=category, amount=f"{200 + index}.00"
        )

    body = (await api_client.get(f"{D}/budget-variance")).json()

    assert [r["category"] for r in body["rows"]] == [f"Kategoria {i}" for i in (6, 5, 4, 3, 2)]
    # Five listed, all seven counted.
    assert body["over_count"] == 7


async def test_a_month_without_budgets_says_so(api_client: AsyncClient) -> None:
    body = (await api_client.get(f"{D}/budget-variance")).json()
    assert body["has_budgets"] is False
    assert body["rows"] == []


# ── Top merchants and largest expenses ───────────────────────────────────────


async def test_top_merchants_count_the_thirty_days_up_to_yesterday(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-DSH-031"""
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    category = (await create_category(api_client, name="Zakupy"))["id"]
    paid: list[tuple[str, str, datetime.date]] = [
        ("Sklep Wczoraj", "97531.24", TODAY - DAY),
        ("Sklep Dzisiaj", "96420.13", TODAY),
        ("Sklep Dawno", "99000.00", TODAY - 31 * DAY),
        ("Sklep Na Brzegu", "10.00", TODAY - 30 * DAY),
    ]
    for name, amount, day in paid:
        payee = (await create_payee(api_client, name=name))["id"]
        await _book(
            api_client,
            account_id=account,
            category_id=category,
            amount=amount,
            date=day,
            payee_id=payee,
        )

    body = (await api_client.get(f"{D}/top-merchants")).json()

    assert body["start"] == (TODAY - 30 * DAY).isoformat()
    assert body["last"] == (TODAY - DAY).isoformat()
    assert [(r["name"], r["amount"]) for r in body["rows"]] == [
        ("Sklep Wczoraj", "97531.24"),
        ("Sklep Na Brzegu", "10.00"),
    ]


async def test_top_merchants_are_five(api_client: AsyncClient) -> None:
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    category = (await create_category(api_client, name="Zakupy"))["id"]
    for index in range(6):
        payee = (await create_payee(api_client, name=f"Sklep {index}"))["id"]
        await _book(
            api_client,
            account_id=account,
            category_id=category,
            amount=f"{100 + index}.00",
            date=TODAY - 2 * DAY,
            payee_id=payee,
        )

    rows = (await api_client.get(f"{D}/top-merchants")).json()["rows"]

    assert [r["name"] for r in rows] == [f"Sklep {i}" for i in (5, 4, 3, 2, 1)]


async def test_largest_expenses_name_a_row_by_its_description(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-031

    A row without a description is named by its category.
    """
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    category = (await create_category(api_client, name="Wakacje"))["id"]
    await _book(
        api_client,
        account_id=account,
        category_id=category,
        amount="97531.24",
        date=TODAY - DAY,
        description="Zakupy wczoraj",
    )
    await _book(api_client, account_id=account, category_id=category, amount="50.00")
    await _book(
        api_client,
        account_id=account,
        category_id=category,
        amount="99999.00",
        date=TODAY - 31 * DAY,
    )

    body = (await api_client.get(f"{D}/largest-expenses")).json()

    assert [(r["label"], r["category"], r["amount"], r["date"]) for r in body["rows"]] == [
        ("Zakupy wczoraj", "Wakacje", "97531.24", (TODAY - DAY).isoformat()),
        ("Wakacje", "Wakacje", "50.00", TODAY.isoformat()),
    ]


async def test_largest_expenses_leave_out_what_has_not_happened_and_money_lent(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-DSH-031

    As the report counts them: a row dated after today and money lent to a person
    are not spending, however large.
    """
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    category = (await create_category(api_client, name="Wakacje"))["id"]
    await _book(api_client, account_id=account, category_id=category, amount="120.00")
    await _book(
        api_client,
        account_id=account,
        category_id=category,
        amount="88888.00",
        date=TODAY + DAY,
        description="Jutro",
    )
    lent = await _book(
        api_client,
        account_id=account,
        category_id=category,
        amount="77777.00",
        description="Pożyczka dla Oli",
    )
    loan = await api_client.post(
        "/api/v1/personal-loans/",
        json={
            "counterparty_name": "Ola",
            "direction": "outgoing",
            "principal": "77777.00",
            "opened_at": TODAY.isoformat(),
            "transaction_id": lent,
        },
    )
    assert loan.status_code == 201, loan.text

    body = (await api_client.get(f"{D}/largest-expenses")).json()

    assert [(r["label"], r["amount"]) for r in body["rows"]] == [("Wakacje", "120.00")]


# ── Upcoming planned ─────────────────────────────────────────────────────────


async def test_upcoming_planned_signs_by_kind_and_offers_what_is_due(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-DSH-030

    Due today: may be posted. In five days: not yet. A transfer is not money out, so it
    is unsigned. Past the fortnight, or paused: not listed.
    """
    main = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    savings = (await create_account(api_client, name="Oszczędności", balance="0.00"))["id"]
    rent = await _plan(api_client, name="Czynsz", amount="2345.67", account_id=main)
    await _plan(
        api_client,
        name="Ubezpieczenie",
        amount="321.00",
        account_id=main,
        start_date=TODAY + 5 * DAY,
    )
    await _plan(
        api_client,
        name="Pensja",
        amount="6000.00",
        type="income",
        account_id=main,
        start_date=TODAY + 6 * DAY,
    )
    await _plan(
        api_client,
        name="Na oszczędności",
        amount="500.00",
        type="transfer",
        account_id=main,
        target_account_id=savings,
        start_date=TODAY + 7 * DAY,
    )
    await _plan(
        api_client, name="Za daleko", amount="1.00", account_id=main, start_date=TODAY + 15 * DAY
    )
    paused = await _plan(api_client, name="Wstrzymany", amount="1.00", account_id=main)
    await api_client.post(f"/api/v1/planned-transactions/{paused}/toggle-active")

    body = (await api_client.get(f"{D}/upcoming-planned")).json()

    assert [body["start"], body["end"]] == [TODAY.isoformat(), (TODAY + 14 * DAY).isoformat()]
    assert [(r["name"], r["amount"], r["direction"], r["can_post"]) for r in body["rows"]] == [
        ("Czynsz", "-2345.67", "out", True),
        ("Ubezpieczenie", "-321.00", "out", False),
        ("Pensja", "6000.00", "in", False),
        ("Na oszczędności", "500.00", "flat", False),
    ]

    posted = await api_client.post(
        "/api/v1/payment-calendar/post",
        json={"occurrences": [{"planned_id": rent, "date": TODAY.isoformat()}]},
    )
    assert posted.status_code == 200, posted.text
    after = (await api_client.get(f"{D}/upcoming-planned")).json()
    assert "Czynsz" not in [r["name"] for r in after["rows"]]


async def test_upcoming_planned_lists_six(api_client: AsyncClient) -> None:
    main = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    for index in range(8):
        await _plan(
            api_client,
            name=f"Plan {index}",
            amount="10.00",
            account_id=main,
            start_date=TODAY + index * DAY,
        )

    rows = (await api_client.get(f"{D}/upcoming-planned")).json()["rows"]

    assert [r["name"] for r in rows] == [f"Plan {i}" for i in range(6)]


# ── Recent transactions ──────────────────────────────────────────────────────


async def test_recent_transactions_sign_a_transfer_leg_by_its_direction(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-DSH-011

    A leg leaving mBank reads -500.00, one arriving on PKO BP +500.00. A pair of
    internal legs is left out.
    """
    mbank = (await create_account(api_client, name="mBank", balance="0.00"))["id"]
    pko = (await create_account(api_client, name="PKO BP", balance="0.00"))["id"]
    food = (await create_category(api_client, name="Żywność"))["id"]
    await _book(
        api_client,
        account_id=mbank,
        amount="500.00",
        type="transfer",
        transfer_direction="out",
        description="leaving",
    )
    await _book(
        api_client,
        account_id=pko,
        amount="500.00",
        type="transfer",
        transfer_direction="in",
        description="arriving",
    )
    await _book(api_client, account_id=mbank, category_id=food, amount="128.74", description="Lidl")
    pair = await api_client.post(
        "/api/v1/transactions/transfers",
        json={
            "from_account_id": mbank,
            "to_account_id": pko,
            "amount": "99.00",
            "date": TODAY.isoformat(),
            "description": "internal",
        },
    )
    assert pair.status_code == 201, pair.text

    rows = (await api_client.get(f"{D}/recent-transactions")).json()["rows"]

    assert {
        (r["description"], r["account"], r["category"], r["signed_amount"], r["tone"]) for r in rows
    } == {
        ("leaving", "mBank", None, "-500.00", "flat"),
        ("arriving", "PKO BP", None, "500.00", "flat"),
        ("Lidl", "mBank", "Żywność", "-128.74", "out"),
    }


async def test_recent_transactions_are_ten(api_client: AsyncClient) -> None:
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    category = (await create_category(api_client, name="Zakupy"))["id"]
    for index in range(12):
        await _book(
            api_client,
            account_id=account,
            category_id=category,
            amount="1.00",
            date=TODAY - index * DAY,
            description=f"Zakup {index}",
        )

    rows = (await api_client.get(f"{D}/recent-transactions")).json()["rows"]

    assert [r["description"] for r in rows] == [f"Zakup {i}" for i in range(10)]


# ── Who may ask ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("route", ROUTES)
async def test_nobody_signed_in_is_refused(api_client_unauth: AsyncClient, route: str) -> None:
    assert (await api_client_unauth.get(f"{D}/{route}")).status_code == 401


async def test_a_family_sees_only_its_own_activity(world: World) -> None:
    """What the Kowalscy booked is not on the Nowakowie's dashboard."""
    kowalski = world.new_browser()
    await kowalski.sign_in(world.kowalscy)
    proof = await kowalski.proof()
    account = (
        await kowalski.http.post(
            "/api/v1/accounts/", json={"name": "Konto", "type": "checking"}, headers=proof
        )
    ).json()
    fun = (
        await kowalski.http.post(
            "/api/v1/categories/", json={"name": "Rozrywka", "type": "expense"}, headers=proof
        )
    ).json()
    booked = await kowalski.http.post(
        "/api/v1/transactions/",
        json={
            "account_id": account["id"],
            "category_id": fun["id"],
            "amount": "75.00",
            "type": "expense",
            "date": TODAY.isoformat(),
            "description": "Kino Kowalskich",
        },
        headers=proof,
    )
    assert booked.status_code == 201, booked.text

    nowak = world.new_browser()
    await nowak.sign_in(world.nowakowie)

    theirs = (await kowalski.http.get(f"{D}/recent-transactions")).json()["rows"]
    ours = (await nowak.http.get(f"{D}/recent-transactions")).json()["rows"]
    assert [r["description"] for r in theirs] == ["Kino Kowalskich"]
    assert ours == []
