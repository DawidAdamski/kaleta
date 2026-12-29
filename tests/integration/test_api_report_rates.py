# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/reports/savings-rate``, ``/yoy`` and ``/ytd`` — what their pages read.

Covers: KAL-RPT-201, KAL-RPT-202, KAL-RPT-203

Amounts are literals; the reports' rules (the target, the average, the months a
year in progress is compared on, the share of all expenses) are checked here.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from httpx import AsyncClient

from tests.integration.conftest import create_account, create_category

R = "/api/v1/reports"
TODAY = datetime.date.today()


def _months_back(count: int) -> datetime.date:
    """The 10th of the month ``count`` months before this one."""
    index = TODAY.year * 12 + TODAY.month - 1 - count
    return datetime.date(index // 12, index % 12 + 1, 10)


async def _book(
    client: AsyncClient, account_id: int, category_id: int, amount: str, kind: str, day: str
) -> None:
    resp = await client.post(
        "/api/v1/transactions/",
        json={
            "account_id": account_id,
            "category_id": category_id,
            "amount": amount,
            "type": kind,
            "date": day,
        },
    )
    assert resp.status_code == 201, resp.text


async def _ledger(client: AsyncClient) -> tuple[int, int, int]:
    """An account, an income and an expense category."""
    account = await create_account(client, name="mKonto", balance="0.00")
    salary = (await create_category(client, name="Pensja", type="income"))["id"]
    rent = (await create_category(client, name="Czynsz", type="expense"))["id"]
    return account["id"], salary, rent


async def test_the_savings_rate_of_each_month(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-201"""
    account, salary, rent = await _ledger(api_client)
    two_back = _months_back(2).isoformat()
    this_month = TODAY.replace(day=1).isoformat()
    await _book(api_client, account, salary, "4000.00", "income", two_back)
    await _book(api_client, account, rent, "3000.00", "expense", two_back)
    await _book(api_client, account, salary, "1000.00", "income", this_month)
    await _book(api_client, account, rent, "900.00", "expense", this_month)

    resp = await api_client.get(f"{R}/savings-rate", params={"months": 3})

    assert resp.status_code == 200
    body = resp.json()
    first, middle, last = body["months"]
    assert (first["income"], first["expenses"], first["savings"]) == (
        "4000.00",
        "3000.00",
        "1000.00",
    )
    assert Decimal(first["rate_pct"]) == Decimal("25")
    assert (first["meets_target"], first["in_progress"]) == (True, False)
    # A month without income has no rate, and has not met the target.
    assert (middle["rate_pct"], middle["meets_target"]) == (None, False)
    assert Decimal(last["rate_pct"]) == Decimal("10")
    assert (last["meets_target"], last["in_progress"]) == (False, True)
    assert (last["year"], last["month"]) == (TODAY.year, TODAY.month)
    assert Decimal(body["target_pct"]) == Decimal("20")
    # (25 + 0 + 10) / 3: the month without income counts as 0%.
    assert Decimal(body["average_pct"]).quantize(Decimal("0.01")) == Decimal("11.67")
    assert body["empty"] is False


async def test_the_savings_rate_of_an_empty_ledger(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-201"""
    body = (await api_client.get(f"{R}/savings-rate")).json()
    assert len(body["months"]) == 12
    assert body["empty"] is True
    for months in (0, 61):
        resp = await api_client.get(f"{R}/savings-rate", params={"months": months})
        assert resp.status_code == 422


async def test_a_past_year_against_the_year_before(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-202"""
    account, salary, rent = await _ledger(api_client)
    await _book(api_client, account, rent, "1000.00", "expense", "2022-03-10")
    await _book(api_client, account, rent, "500.00", "expense", "2022-05-10")
    await _book(api_client, account, rent, "1200.00", "expense", "2023-03-10")
    await _book(api_client, account, salary, "2000.00", "income", "2022-06-10")
    await _book(api_client, account, salary, "1500.00", "income", "2023-06-10")

    spent = (await api_client.get(f"{R}/yoy", params={"year": 2023})).json()
    assert spent["months_compared"] == 12
    assert (spent["this_year_to_date"], spent["last_year_same_months"]) == ("1200.00", "1500.00")
    assert spent["delta_to_date"] == spent["total_delta"] == "-300.00"
    assert (spent["favourable"], spent["empty"]) == (True, False)

    earned = (await api_client.get(f"{R}/yoy", params={"year": 2023, "basis": "income"})).json()
    assert earned["delta_to_date"] == "-500.00"
    # Less income is bad news (the old page coloured it green).
    assert earned["favourable"] is False

    nothing = (await api_client.get(f"{R}/yoy", params={"year": 2030})).json()
    assert (nothing["favourable"], nothing["empty"]) == (None, True)


async def test_this_year_is_compared_with_the_same_months(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-202"""
    body = (await api_client.get(f"{R}/yoy", params={"year": TODAY.year})).json()
    assert body["months_compared"] == TODAY.month
    refused = await api_client.get(f"{R}/yoy", params={"year": 2023, "basis": "transfer"})
    assert refused.status_code == 422


async def test_the_summary_of_a_year(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-203"""
    account, salary, rent = await _ledger(api_client)
    food = (await create_category(api_client, name="Jedzenie", type="expense"))["id"]
    await _book(api_client, account, salary, "10000.00", "income", "2021-02-10")
    await _book(api_client, account, rent, "3000.00", "expense", "2021-02-12")
    await _book(api_client, account, food, "1500.00", "expense", "2021-11-20")

    body = (await api_client.get(f"{R}/ytd", params={"year": 2021})).json()

    assert (body["income"], body["expenses"], body["net"]) == ("10000.00", "4500.00", "5500.00")
    assert Decimal(body["savings_rate_pct"]) == Decimal("55")
    assert (body["start"], body["end"], body["empty"]) == ("2021-01-01", "2021-12-31", False)
    rows = [(c["category"], c["amount"]) for c in body["top_expense_categories"]]
    assert rows == [("Czynsz", "3000.00"), ("Jedzenie", "1500.00")]
    shares = [
        Decimal(c["share_pct"]).quantize(Decimal("0.01")) for c in body["top_expense_categories"]
    ]
    assert shares == [Decimal("66.67"), Decimal("33.33")]

    this_year = (await api_client.get(f"{R}/ytd")).json()
    assert (this_year["end"], this_year["empty"]) == (TODAY.isoformat(), True)


async def test_the_rates_need_a_signed_in_member(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-RPT-201, KAL-RPT-202, KAL-RPT-203"""
    for path in ("savings-rate", "yoy?year=2025", "ytd"):
        resp = await api_client_unauth.get(f"{R}/{path}")
        assert (resp.status_code, resp.json()["error"]["code"]) == (401, "unauthorized")
