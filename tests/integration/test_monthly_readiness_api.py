# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/monthly-readiness`` gives the Monthly Readiness page, and how it refuses.

Covers: KAL-RDY-002, KAL-RDY-003, KAL-RDY-004, KAL-RDY-005, KAL-RDY-006,
KAL-RDY-007

Figures are the literals of the KAL-RDY scenarios. The month is the server's.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ValidationError
from kaleta.models.transaction import Transaction
from kaleta.services.budget_service import BudgetService
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, transaction_payload

READINESS = "/api/v1/monthly-readiness"
TODAY = datetime.date.today()


def _months_back(months: int) -> datetime.date:
    index = TODAY.year * 12 + TODAY.month - 1 - months
    return datetime.date(index // 12, index % 12 + 1, 1)


LAST = _months_back(1)


async def _page(client: AsyncClient) -> dict[str, Any]:
    response = await client.get(READINESS)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_reading_the_page_writes_nothing(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """The old page created the month's row on every visit."""
    from sqlalchemy import func, select

    from kaleta.models.monthly_readiness import MonthlyReadiness

    body = await _page(api_client)

    assert (body["year"], body["month"], body["done_count"], body["ready"]) == (
        TODAY.year,
        TODAY.month,
        0,
        False,
    )
    rows = (await session.execute(select(func.count(MonthlyReadiness.id)))).scalar_one()
    assert rows == 0


async def test_closing_last_month(api_client: AsyncClient, session: AsyncSession) -> None:
    """Covers: KAL-RDY-002, KAL-RDY-003"""
    account = await create_account(api_client, name="Konto")
    food = await create_category(api_client, name="Food")
    clean = await _page(api_client)
    assert clean["close"]["uncategorised_count"] == 0

    for index in range(3):
        await api_client.post(
            "/api/v1/transactions/",
            json=transaction_payload(
                account["id"], food["id"], date=str(LAST), description=f"rdy {index}"
            ),
        )
    await session.execute(update(Transaction).values(category_id=None))
    await session.commit()

    body = await _page(api_client)
    assert body["close"]["uncategorised_count"] == 3
    last_day = _months_back(0) - datetime.timedelta(days=1)
    assert body["close"]["review_href"] == (f"/transactions?date_from={LAST}&date_to={last_day}")

    marked = (await api_client.put(f"{READINESS}/stages/1", json={"done": True})).json()
    assert (marked["close"]["done"], marked["done_count"]) == (True, 1)


async def test_confirming_income_compares_expected_and_actual(api_client: AsyncClient) -> None:
    """Covers: KAL-RDY-004"""
    account = await create_account(api_client, name="Konto")
    salary = await create_category(api_client, name="Salary", type="income")
    await _plan(api_client, "Salary", "5000.00", account["id"], salary["id"], kind="income")
    await api_client.post(
        "/api/v1/transactions/",
        json=transaction_payload(
            account["id"], salary["id"], amount="5000.00", type="income", date=str(TODAY)
        ),
    )

    body = await _page(api_client)
    assert body["income"]["rows"] == [
        {
            "planned_id": body["income"]["rows"][0]["planned_id"],
            "name": "Salary",
            "expected": "5000.00",
            "actual": "5000.00",
            "received": True,
        }
    ]

    marked = (await api_client.put(f"{READINESS}/stages/2", json={"done": True})).json()
    assert marked["income"]["done"] is True


async def test_copying_budgets_forward_keeps_what_is_set(api_client: AsyncClient) -> None:
    """Covers: KAL-RDY-005"""
    food = await create_category(api_client, name="Food")
    rent = await create_category(api_client, name="Rent")
    for category, amount, day in (
        (food, "400.00", LAST),
        (rent, "2000.00", LAST),
        (food, "450.00", TODAY),
    ):
        await api_client.post(
            "/api/v1/budgets/",
            json={
                "category_id": category["id"],
                "amount": amount,
                "month": day.month,
                "year": day.year,
            },
        )

    before = await _page(api_client)
    assert (before["allocate"]["new_count"], before["allocate"]["skipped_count"]) == (1, 1)
    assert before["allocate"]["can_copy"] is True

    copied = (await api_client.post(f"{READINESS}/copy-budgets")).json()

    assert copied["written"] == 1
    assert copied["page"]["allocate"]["done"] is True
    assert copied["page"]["allocate"]["can_copy"] is False
    budgets = (
        await api_client.get("/api/v1/budgets/", params={"year": TODAY.year, "month": TODAY.month})
    ).json()
    assert sorted((b["category_id"], b["amount"]) for b in budgets) == sorted(
        [(food["id"], "450.00"), (rent["id"], "2000.00")]
    )


async def test_a_copy_that_fails_half_way_changes_nothing(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stage and the budgets are one transaction (the old page made two)."""
    rent = await create_category(api_client, name="Rent")
    await api_client.post(
        "/api/v1/budgets/",
        json={
            "category_id": rent["id"],
            "amount": "2000.00",
            "month": LAST.month,
            "year": LAST.year,
        },
    )

    async def broken(self: BudgetService, entries: list[Any]) -> int:
        raise ValidationError("The database went away.")

    monkeypatch.setattr(BudgetService, "bulk_upsert", broken)
    refused = await api_client.post(f"{READINESS}/copy-budgets")

    assert refused.status_code == 422
    body = await _page(api_client)
    assert body["allocate"]["done"] is False
    assert body["allocate"]["new_count"] == 1


async def test_a_seen_bill_is_kept_for_every_occurrence(api_client: AsyncClient) -> None:
    """Covers: KAL-RDY-006"""
    account = await create_account(api_client, name="Konto")
    rent = await create_category(api_client, name="Rent")
    planned = await _plan(api_client, "Rent", "2000.00", account["id"], rent["id"])
    pocket = await _plan(
        api_client, "Pocket money", "50.00", account["id"], rent["id"], frequency="weekly"
    )

    body = await _page(api_client)
    assert [(r["name"], r["seen"]) for r in body["bills"]["rows"] if r["name"] == "Rent"] == [
        ("Rent", False)
    ]

    seen = (await api_client.put(f"{READINESS}/bills/{pocket}", json={"seen": True})).json()

    weekly = [r["seen"] for r in seen["bills"]["rows"] if r["planned_id"] == pocket]
    assert len(weekly) >= 4 and all(weekly)
    again = await _page(api_client)
    assert [r["seen"] for r in again["bills"]["rows"] if r["planned_id"] == planned] == [False]


async def test_four_stages_make_the_month_ready(api_client: AsyncClient) -> None:
    """Covers: KAL-RDY-007"""
    for stage in (1, 2, 3, 4):
        body = (await api_client.put(f"{READINESS}/stages/{stage}", json={"done": True})).json()
    assert (body["done_count"], body["ready"]) == (4, True)

    undone = (await api_client.put(f"{READINESS}/stages/2", json={"done": False})).json()
    assert (undone["done_count"], undone["ready"]) == (3, False)


async def test_refusals(api_client: AsyncClient, api_client_unauth: AsyncClient) -> None:
    assert (await api_client.put(f"{READINESS}/stages/5", json={"done": True})).status_code == 422
    assert (
        await api_client.put(f"{READINESS}/bills/3000000000", json={"seen": True})
    ).status_code == 422
    missing = await api_client.put(f"{READINESS}/bills/999999", json={"seen": True})
    assert missing.status_code == 404
    assert missing.json()["error"]["message_key"] == "errors.planned_transaction.not_found"
    assert (await api_client_unauth.get(READINESS)).status_code == 401
    assert (await api_client_unauth.post(f"{READINESS}/copy-budgets")).status_code == 401


async def test_another_familys_bill_is_not_there(world: World) -> None:
    jan = world.new_browser()
    await jan.sign_in(world.kowalscy)
    ewa = world.new_browser()
    await ewa.sign_in(world.nowakowie)
    proof = await jan.proof()
    account = (
        await jan.http.post(
            "/api/v1/accounts/", json={"name": "Konto", "type": "checking"}, headers=proof
        )
    ).json()
    planned = await jan.http.post(
        "/api/v1/planned-transactions/",
        json={
            "name": "Rent",
            "amount": "2000.00",
            "type": "transfer",
            "account_id": account["id"],
            "frequency": "monthly",
            "start_date": str(TODAY.replace(day=1)),
        },
        headers=proof,
    )
    assert planned.status_code == 201, planned.text

    refused = await ewa.http.put(
        f"{READINESS}/bills/{planned.json()['id']}", json={"seen": True}, headers=await ewa.proof()
    )

    assert refused.status_code == 404


async def _plan(
    client: AsyncClient,
    name: str,
    amount: str,
    account_id: int,
    category_id: int,
    *,
    kind: str = "expense",
    frequency: str = "monthly",
) -> int:
    response = await client.post(
        "/api/v1/planned-transactions/",
        json={
            "name": name,
            "amount": amount,
            "type": kind,
            "account_id": account_id,
            "category_id": category_id,
            "frequency": frequency,
            "start_date": str(TODAY.replace(day=1)),
        },
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])
