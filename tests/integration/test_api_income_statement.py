# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/reports/income-statement`` and ``/period`` — what the report frame reads.

Covers: KAL-RPT-014, KAL-DBT-004

Amounts are the literals of the scenarios.
"""

from __future__ import annotations

import datetime

from httpx import AsyncClient

from tests.integration.conftest import create_account, create_category

R = "/api/v1/reports"


async def _book(
    client: AsyncClient, account_id: int, category_id: int, amount: str, kind: str, day: str
) -> int:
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
    return int(resp.json()["id"])


async def test_the_income_statement_of_march(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-014, KAL-DBT-004"""
    account = await create_account(api_client, name="mKonto", balance="0.00")
    salary = (await create_category(api_client, name="Pensja", type="income"))["id"]
    rent = (await create_category(api_client, name="Czynsz", type="expense"))["id"]
    food = (await create_category(api_client, name="Jedzenie", type="expense"))["id"]
    lent = (await create_category(api_client, name="Przelew Marek", type="expense"))["id"]
    await _book(api_client, account["id"], salary, "5000.00", "income", "2025-03-10")
    await _book(api_client, account["id"], rent, "1800.00", "expense", "2025-03-10")
    await _book(api_client, account["id"], food, "420.50", "expense", "2025-03-11")
    loan_tx = await _book(api_client, account["id"], lent, "400.00", "expense", "2025-03-12")
    loan = await api_client.post(
        "/api/v1/personal-loans/",
        json={
            "counterparty_name": "Marek",
            "direction": "outgoing",
            "principal": "400.00",
            "opened_at": "2025-03-12",
            "transaction_id": loan_tx,
        },
    )
    assert loan.status_code == 201, loan.text

    resp = await api_client.get(f"{R}/income-statement", params={"year": 2025, "month": 3})

    assert resp.status_code == 200
    body = resp.json()
    assert body["income_by_category"] == [{"category": "Pensja", "amount": "5000.00"}]
    assert sorted((row["category"], row["amount"]) for row in body["expense_by_category"]) == [
        ("Czynsz", "1800.00"),
        ("Jedzenie", "420.50"),
    ]
    assert (body["total_income"], body["total_expenses"], body["net"]) == (
        "5000.00",
        "2220.50",
        "2779.50",
    )
    # KAL-DBT-004: the 400.00 is a loan line, not an expense.
    assert body["loans"] == [{"direction": "out", "amount": "400.00"}]


async def test_a_month_without_loans_has_no_loan_lines(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-014"""
    resp = await api_client.get(f"{R}/income-statement", params={"year": 2030, "month": 1})
    assert resp.status_code == 200
    assert (resp.json()["loans"], resp.json()["net"]) == ([], "0")


async def test_the_period_starts_today_and_offers_the_years_with_data(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-RPT-014"""
    today = datetime.date.today()
    empty = (await api_client.get(f"{R}/period")).json()
    assert empty == {
        "year": today.year,
        "month": today.month,
        "start": today.replace(day=1).isoformat(),
        "end": today.isoformat(),
        "years": [today.year],
    }

    account = await create_account(api_client, name="mKonto", balance="0.00")
    food = (await create_category(api_client, name="Jedzenie", type="expense"))["id"]
    await _book(api_client, account["id"], food, "12.00", "expense", f"{today.year - 3}-05-01")

    years = (await api_client.get(f"{R}/period")).json()["years"]
    assert years == list(range(today.year - 3, today.year + 1))


async def test_a_reversed_or_too_long_range_is_refused_at_its_end(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-API-016 — the frame shows the refusal at the period's end field."""
    for path in ("spending-by-category", "top-merchants"):
        reversed_ = await api_client.get(
            f"{R}/{path}", params={"start": "2025-03-10", "end": "2025-03-01"}
        )
        too_long = await api_client.get(
            f"{R}/{path}", params={"start": "2025-01-01", "end": "2026-01-04"}
        )
        assert [reversed_.status_code, too_long.status_code] == [422, 422]
        assert reversed_.json()["error"]["message_key"] == "errors.report.range_reversed"
        assert too_long.json()["error"]["message_key"] == "errors.report.range_too_long"
        assert too_long.json()["error"]["params"] == {"days": "366"}
        assert {reversed_.json()["error"]["field"], too_long.json()["error"]["field"]} == {"end"}


async def test_the_period_needs_a_signed_in_member(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-RPT-014"""
    for path in ("period", "income-statement?year=2025&month=3"):
        resp = await api_client_unauth.get(f"{R}/{path}")
        assert (resp.status_code, resp.json()["error"]["code"]) == (401, "unauthorized")
