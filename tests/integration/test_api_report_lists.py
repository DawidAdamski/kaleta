# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/reports/largest-transactions`` and ``/budget-variance`` — the list reports.

Covers: KAL-RPT-301, KAL-RPT-302

Amounts and names are the literals of the scenarios.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from httpx import AsyncClient

from tests.integration.conftest import create_account, create_category

R = "/api/v1/reports"
TODAY = datetime.date.today()


async def _book(
    client: AsyncClient,
    account_id: int,
    category_id: int,
    amount: str,
    day: datetime.date,
    kind: str = "expense",
    description: str = "",
) -> int:
    resp = await client.post(
        "/api/v1/transactions/",
        json={
            "account_id": account_id,
            "category_id": category_id,
            "amount": amount,
            "type": kind,
            "date": day.isoformat(),
            "description": description,
        },
    )
    assert resp.status_code == 201, resp.text
    return int(resp.json()["id"])


async def _budget(client: AsyncClient, category_id: int, amount: str) -> None:
    resp = await client.post(
        "/api/v1/budgets/",
        json={"category_id": category_id, "amount": amount, "month": 5, "year": 2025},
    )
    assert resp.status_code == 201, resp.text


async def test_the_largest_expenses_that_have_happened(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-301"""
    account = await create_account(api_client, name="mKonto", balance="0.00")
    spend = (await create_category(api_client, name="Wydatki", type="expense"))["id"]
    sale = (await create_category(api_client, name="Sprzedaż", type="income"))["id"]
    days = datetime.timedelta
    roof = await _book(
        api_client, account["id"], spend, "912345.67", TODAY - days(3), description="Dach"
    )
    await _book(api_client, account["id"], spend, "845000.00", TODAY - days(10), description="Auto")
    await _book(api_client, account["id"], spend, "880000.00", TODAY - days(60), description="Łódź")
    await _book(api_client, account["id"], sale, "990000.00", TODAY - days(5), "income")
    await _book(api_client, account["id"], spend, "999999.00", TODAY + days(7))

    wide = (await api_client.get(f"{R}/largest-transactions", params={"days": 90})).json()
    narrow = (await api_client.get(f"{R}/largest-transactions", params={"days": 30})).json()

    assert [row["description"] for row in wide["rows"]] == ["Dach", "Łódź", "Auto"]
    assert wide["rows"][0] == {
        "id": roof,
        "date": (TODAY - days(3)).isoformat(),
        "account_id": account["id"],
        "account": "mKonto",
        "category": "Wydatki",
        "description": "Dach",
        "amount": "912345.67",
    }
    assert (wide["start"], wide["end"]) == ((TODAY - days(90)).isoformat(), TODAY.isoformat())
    assert [row["description"] for row in narrow["rows"]] == ["Dach", "Auto"]
    one = (await api_client.get(f"{R}/largest-transactions", params={"limit": 1})).json()
    assert [row["description"] for row in one["rows"]] == ["Dach"]


async def test_loan_money_is_not_a_large_expense(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-301 — lending is neither income nor expense (KAL-DBT-004)."""
    account = await create_account(api_client, name="mKonto", balance="0.00")
    lent = (await create_category(api_client, name="Przelew Marek", type="expense"))["id"]
    loan_tx = await _book(api_client, account["id"], lent, "400.00", TODAY)
    loan = await api_client.post(
        "/api/v1/personal-loans/",
        json={
            "counterparty_name": "Marek",
            "direction": "outgoing",
            "principal": "400.00",
            "opened_at": TODAY.isoformat(),
            "transaction_id": loan_tx,
        },
    )
    assert loan.status_code == 201, loan.text

    body = (await api_client.get(f"{R}/largest-transactions")).json()

    assert body["rows"] == []


async def test_the_window_and_the_limit_are_bounded(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-301"""
    asked = [
        {"days": 0},
        {"days": 367},
        {"limit": 0},
        {"limit": 101},
        {"days": "many"},
    ]
    for params in asked:
        resp = await api_client.get(f"{R}/largest-transactions", params=params)
        assert resp.status_code == 422, params
        assert resp.json()["error"]["code"] == "validation_error"
    edge = await api_client.get(f"{R}/largest-transactions", params={"days": 366, "limit": 100})
    assert edge.status_code == 200


async def test_budget_against_spending_for_may(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-302"""
    account = await create_account(api_client, name="mKonto", balance="0.00")
    home = (await create_category(api_client, name="Dom", type="expense"))["id"]
    cinema = (await create_category(api_client, name="Kino", type="expense"))["id"]
    gifts = (await create_category(api_client, name="Prezenty", type="expense"))["id"]
    gone = (await create_category(api_client, name="Usunięta", type="expense"))["id"]
    await _budget(api_client, home, "1000.00")
    await _budget(api_client, cinema, "300.00")
    may = datetime.date(2025, 5, 12)
    for category_id, amount in ((home, "1250.00"), (cinema, "120.00"), (gifts, "80.00")):
        await _book(api_client, account["id"], category_id, amount, may)
    await _book(api_client, account["id"], gone, "40.00", may)
    # The 1st of June is not May's, whatever day the budget month starts on.
    await _book(api_client, account["id"], home, "999.00", datetime.date(2025, 6, 1))
    assert (await api_client.delete(f"/api/v1/categories/{gone}")).status_code == 204

    body = (await api_client.get(f"{R}/budget-variance", params={"year": 2025, "month": 5})).json()

    rows = {row["category_id"]: row for row in body["rows"]}
    assert [row["category_id"] for row in body["rows"]] == [home, cinema, gifts, None]
    assert (body["total_planned"], body["total_actual"], body["over_budget_count"]) == (
        "1300.00",
        "1490.00",
        1,
    )
    assert (rows[home]["planned"], rows[home]["actual"], rows[home]["variance"]) == (
        "1000.00",
        "1250.00",
        "-250.00",
    )
    assert rows[home]["over_budget"] is True
    assert (Decimal(rows[gifts]["planned"]), rows[gifts]["variance"]) == (Decimal(0), "-80.00")
    assert (rows[gifts]["variance_pct"], rows[gifts]["over_budget"]) == (None, False)
    assert (rows[None]["category"], rows[None]["actual"]) == ("—", "40.00")


async def test_two_categories_of_one_name_keep_a_plan_each(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-302 — budgets were keyed by name, and one plan was lost."""
    account = await create_account(api_client, name="mKonto", balance="0.00")
    home = (await create_category(api_client, name="Dom", type="expense"))["id"]
    car = (await create_category(api_client, name="Auto", type="expense"))["id"]
    home_other = (await create_category(api_client, name="Inne", type="expense", parent_id=home))[
        "id"
    ]
    car_other = (await create_category(api_client, name="Inne", type="expense", parent_id=car))[
        "id"
    ]
    await _budget(api_client, home_other, "200.00")
    await _budget(api_client, car_other, "500.00")
    may = datetime.date(2025, 5, 12)
    await _book(api_client, account["id"], home_other, "250.00", may)
    await _book(api_client, account["id"], car_other, "100.00", may)

    body = (await api_client.get(f"{R}/budget-variance", params={"year": 2025, "month": 5})).json()

    rows = {row["category_id"]: row for row in body["rows"]}
    assert set(rows) == {home_other, car_other}
    assert {row["category"] for row in body["rows"]} == {"Inne"}
    assert (rows[home_other]["planned"], rows[home_other]["actual"]) == ("200.00", "250.00")
    assert (rows[car_other]["planned"], rows[car_other]["actual"]) == ("500.00", "100.00")
    assert (rows[home_other]["over_budget"], rows[car_other]["over_budget"]) == (True, False)
    assert (body["total_planned"], body["over_budget_count"]) == ("700.00", 1)


async def test_the_list_reports_need_a_signed_in_member(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-RPT-301, KAL-RPT-302"""
    for path in ("largest-transactions", "budget-variance?year=2025&month=5"):
        resp = await api_client_unauth.get(f"{R}/{path}")
        assert (resp.status_code, resp.json()["error"]["code"]) == (401, "unauthorized")
