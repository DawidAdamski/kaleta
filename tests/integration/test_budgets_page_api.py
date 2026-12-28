# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/budgets``: what the Budgets page (SPA) reads and writes.

The month the page opens on, the Overview's named ranges, the month's dialog, and
the Plan tab: its grid, one cell, a whole year, and copy-forward.

Covers: KAL-BUD-001, KAL-BUD-002, KAL-BUD-004, KAL-BUD-011, KAL-CMP-001
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from kaleta.services.budget_service import budget_period_for_date, split_yearly_total
from tests.integration.browser_sessions import Browser, World
from tests.integration.conftest import (
    budget_payload,
    create_account,
    create_category,
    transaction_payload,
)

B = "/api/v1/budgets"
MISSING_ID = 2_000_000_000


async def _expense(client: AsyncClient, name: str, **fields: Any) -> int:
    return int((await create_category(client, name=name, type="expense", **fields))["id"])


async def _month(client: AsyncClient, year: int, month: int) -> dict[int, Decimal]:
    resp = await client.get(f"{B}/", params={"year": year, "month": month})
    assert resp.status_code == 200, resp.text
    return {b["category_id"]: Decimal(b["amount"]) for b in resp.json()}


def _refusal(resp: Any) -> dict[str, Any]:
    return dict(resp.json()["error"])


# ── The month the page opens on ──────────────────────────────────────────────


async def test_the_period_follows_the_start_day_of_this_browser(world: World) -> None:
    laptop: Browser = world.new_browser()
    await laptop.sign_in(world.kowalscy)
    today = datetime.date.today()

    resp = await laptop.http.get(f"{B}/period")
    assert resp.status_code == 200, resp.text
    years = list(range(today.year - 2, today.year + 3))
    assert resp.json() == {
        "year": today.year,
        "month": today.month,
        "start_day": 1,
        "years": years,
    }

    laptop.bucket["budget_month_start_day"] = 40
    body = (await laptop.http.get(f"{B}/period")).json()
    year, month = budget_period_for_date(today, start_day=28)
    assert (body["year"], body["month"], body["start_day"]) == (year, month, 28)
    assert year in body["years"]


async def test_the_period_is_for_a_browser_only(api_client: AsyncClient) -> None:
    assert (await api_client.get(f"{B}/period")).status_code == 401


def test_a_day_before_the_start_day_is_the_month_before() -> None:
    assert budget_period_for_date(datetime.date(2026, 3, 9), start_day=10) == (2026, 2)
    assert budget_period_for_date(datetime.date(2026, 1, 9), start_day=10) == (2025, 12)
    assert budget_period_for_date(datetime.date(2026, 3, 10), start_day=10) == (2026, 3)
    assert budget_period_for_date(datetime.date(2026, 3, 1), start_day=1) == (2026, 3)


# ── Overview ─────────────────────────────────────────────────────────────────


async def test_a_named_range_is_resolved_on_the_server(api_client: AsyncClient) -> None:
    today = datetime.date.today()
    resp = await api_client.get(f"{B}/summary", params={"range": "this_year"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["start"], body["end"]) == (f"{today.year}-01-01", f"{today.year}-12-31")

    both = await api_client.get(
        f"{B}/summary", params={"range": "this_year", "start": "2026-01-01", "end": "2026-02-01"}
    )
    assert both.status_code == 422
    assert _refusal(both)["field"] == "range"
    neither = await api_client.get(f"{B}/summary")
    assert neither.status_code == 422
    assert _refusal(neither)["message_key"] == "errors.budget.range_or_dates"
    unknown = await api_client.get(f"{B}/summary", params={"range": "next_decade"})
    assert unknown.status_code == 422


# ── The month's dialog ───────────────────────────────────────────────────────


async def test_the_month_dialog_lists_budgets_and_what_has_none(api_client: AsyncClient) -> None:
    rent = await _expense(api_client, "Czynsz")
    food = await _expense(api_client, "Jedzenie")
    bread = await _expense(api_client, "Pieczywo", parent_id=food)
    await create_category(api_client, name="Pensja", type="income")
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    assert (
        await api_client.post(f"{B}/", json=budget_payload(rent, amount="2000.00", month=4))
    ).status_code == 201
    # Spending without a budget is a row of its own, at 0.
    tx = transaction_payload(account, food, amount="35.00", date="2026-04-03")
    assert (await api_client.post("/api/v1/transactions/", json=tx)).status_code == 201

    resp = await api_client.get(f"{B}/month", params={"year": 2026, "month": 4})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [(r["category_name"], Decimal(r["budget_amount"])) for r in body["budgets"]] == [
        ("Czynsz", Decimal("2000.00")),
        ("Jedzenie", Decimal("0")),
    ]
    assert body["available"] == [{"id": bread, "label": "Jedzenie → Pieczywo"}]


async def test_a_month_budget_is_added_above_zero_only(api_client: AsyncClient) -> None:
    food = await _expense(api_client, "Jedzenie")
    salary = int((await create_category(api_client, name="Pensja", type="income"))["id"])
    body = {"category_id": food, "year": 2026, "month": 5, "amount": "450.505"}

    added = await api_client.post(f"{B}/month", json=body)
    assert added.status_code == 201, added.text
    assert Decimal(added.json()["amount"]) == Decimal("450.51")

    zero = await api_client.post(f"{B}/month", json={**body, "amount": "0"})
    assert zero.status_code == 422
    assert (_refusal(zero)["field"], _refusal(zero)["message_key"]) == (
        "amount",
        "errors.field.above",
    )
    gone = await api_client.post(f"{B}/month", json={**body, "category_id": MISSING_ID})
    assert gone.status_code == 404
    assert _refusal(gone)["field"] == "category_id"
    income = await api_client.post(f"{B}/month", json={**body, "category_id": salary})
    assert income.status_code == 422
    assert _refusal(income)["message_key"] == "errors.budget.expense_only"
    assert await _month(api_client, 2026, 5) == {food: Decimal("450.51")}


# ── The Plan tab ─────────────────────────────────────────────────────────────


async def test_the_grid_plans_the_latest_year_over_earlier_ones(api_client: AsyncClient) -> None:
    """Covers: KAL-CMP-001"""
    food = await _expense(api_client, "Jedzenie")
    bread = await _expense(api_client, "Pieczywo", parent_id=food)
    account = (await create_account(api_client, name="mKonto", balance="0.00"))["id"]
    for amount, date in (("420.00", "2025-12-14"), ("365.00", "2026-02-10")):
        tx = transaction_payload(account, food, amount=amount, date=date)
        assert (await api_client.post("/api/v1/transactions/", json=tx)).status_code == 201
    for month in range(1, 13):
        payload = budget_payload(food, amount="300.00", month=month, year=2026)
        assert (await api_client.post(f"{B}/", json=payload)).status_code == 201

    resp = await api_client.get(f"{B}/plan", params={"years": [2026, 2025], "month": 1})
    assert resp.status_code == 200, resp.text
    grid = resp.json()
    assert (grid["edit_year"], grid["reference_years"]) == (2026, [2025])
    assert grid["copy_target_month"] == 2
    assert 2025 in grid["chip_years"] and 2026 in grid["chip_years"]
    today = datetime.date.today()
    assert grid["current_month"] == (today.month if today.year == 2026 else None)
    assert [(r["name"], r["is_child"]) for r in grid["rows"]] == [
        ("Jedzenie", False),
        ("Pieczywo", True),
    ]
    jedzenie = grid["rows"][0]
    assert Decimal(jedzenie["uniform_monthly"]) == Decimal("300.00")
    assert Decimal(jedzenie["total_planned"]) == Decimal("3600.00")
    assert Decimal(jedzenie["prev_december_actual"]) == Decimal("420.00")
    assert Decimal(jedzenie["months"][1]["actual"]) == Decimal("365.00")
    assert jedzenie["show_actual_row"] is True
    [reference] = jedzenie["references"]
    assert reference["year"] == 2025
    assert Decimal(reference["actuals"][11]) == Decimal("420.00")
    assert grid["rows"][1]["show_actual_row"] is False
    assert Decimal(grid["grand_planned"]) == Decimal("3600.00")
    assert bread == grid["rows"][1]["category_id"]

    too_many = await api_client.get(f"{B}/plan", params={"years": list(range(2000, 2013))})
    assert too_many.status_code == 422
    out_of_range = await api_client.get(f"{B}/plan", params={"years": [1999]})
    assert out_of_range.status_code == 422


async def test_a_cell_is_set_rounded_and_cleared_by_zero(api_client: AsyncClient) -> None:
    """Covers: KAL-BUD-001, KAL-BUD-011"""
    food = await _expense(api_client, "Jedzenie")
    cell = {"category_id": food, "year": 2026, "month": 7}

    resp = await api_client.put(f"{B}/plan/cell", json={**cell, "amount": "800.004"})
    assert resp.status_code == 200, resp.text
    assert Decimal(resp.json()["amount"]) == Decimal("800.00")
    assert await _month(api_client, 2026, 7) == {food: Decimal("800.00")}

    # Below zero is taken as 0, and 0 removes the month.
    resp = await api_client.put(f"{B}/plan/cell", json={**cell, "amount": "-100"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["amount"] is None
    assert await _month(api_client, 2026, 7) == {}
    again = await api_client.put(f"{B}/plan/cell", json={**cell, "amount": "0"})
    assert (again.status_code, again.json()["amount"]) == (200, None)

    gone = await api_client.put(
        f"{B}/plan/cell", json={**cell, "category_id": MISSING_ID, "amount": "5"}
    )
    assert gone.status_code == 404
    assert _refusal(gone)["field"] == "category_id"
    for bad in ({**cell, "month": 13, "amount": "5"}, {**cell, "category_id": 2**31}):
        assert (await api_client.put(f"{B}/plan/cell", json=bad)).status_code == 422


async def test_a_year_is_filled_split_and_cleared_at_once(api_client: AsyncClient) -> None:
    """Covers: KAL-BUD-002"""
    food = await _expense(api_client, "Jedzenie")
    year = {"category_id": food, "year": 2026}

    filled = await api_client.put(f"{B}/plan/months", json={**year, "amount": "300"})
    assert filled.status_code == 200, filled.text
    assert [Decimal(m) for m in filled.json()["months"]] == [Decimal("300.00")] * 12

    split = await api_client.put(f"{B}/plan/yearly-total", json={**year, "yearly_total": "1000"})
    assert split.status_code == 200, split.text
    months = [Decimal(m) for m in split.json()["months"]]
    assert months == [Decimal("83.33")] * 9 + [Decimal(m) for m in ("83.34", "83.34", "83.35")]
    assert sum(months) == Decimal("1000.00")
    assert await _month(api_client, 2026, 12) == {food: Decimal("83.35")}

    # A refusal writes nothing: the split above stays as it was.
    small = await api_client.put(f"{B}/plan/yearly-total", json={**year, "yearly_total": "0.05"})
    assert small.status_code == 422
    assert _refusal(small)["field"] == "yearly_total"
    zero = await api_client.put(f"{B}/plan/months", json={**year, "amount": "0"})
    assert (zero.status_code, _refusal(zero)["field"]) == (422, "amount")
    assert await _month(api_client, 2026, 1) == {food: Decimal("83.33")}

    cleared = await api_client.delete(f"{B}/plan/{food}/2026")
    assert cleared.status_code == 204
    for month in (1, 6, 12):
        assert await _month(api_client, 2026, month) == {}
    assert (await api_client.delete(f"{B}/plan/{MISSING_ID}/2026")).status_code == 404


async def test_copy_previous_takes_the_month_before(api_client: AsyncClient) -> None:
    """Covers: KAL-BUD-004"""
    food = await _expense(api_client, "Jedzenie")
    rent = await _expense(api_client, "Czynsz")
    for category, amount in ((food, "800.00"), (rent, "2000.00")):
        payload = budget_payload(category, amount=amount, month=12, year=2025)
        assert (await api_client.post(f"{B}/", json=payload)).status_code == 201
    kept = budget_payload(rent, amount="2100.00", month=1, year=2026)
    assert (await api_client.post(f"{B}/", json=kept)).status_code == 201

    resp = await api_client.post(f"{B}/copy-previous", json={"year": 2026, "month": 1})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"written": 1}
    assert await _month(api_client, 2026, 1) == {
        food: Decimal("800.00"),
        rent: Decimal("2100.00"),
    }
    bad = await api_client.post(f"{B}/copy-previous", json={"year": 1999, "month": 1})
    assert bad.status_code == 422


async def test_another_familys_category_is_no_category_here(world: World) -> None:
    jan, ewa = world.new_browser(), world.new_browser()
    await jan.sign_in(world.kowalscy)
    await ewa.sign_in(world.nowakowie)
    created = await jan.http.post(
        "/api/v1/categories/",
        json={"name": "Jedzenie", "type": "expense"},
        headers=await jan.proof(),
    )
    assert created.status_code == 201, created.text
    food = created.json()["id"]
    cell = {"category_id": food, "year": 2026, "month": 3, "amount": "100"}
    assert (
        await jan.http.put(f"{B}/plan/cell", json=cell, headers=await jan.proof())
    ).status_code == 200

    proof = await ewa.proof()
    for response in (
        await ewa.http.put(f"{B}/plan/cell", json=cell, headers=proof),
        await ewa.http.post(f"{B}/month", json=cell, headers=proof),
        await ewa.http.put(f"{B}/plan/months", json=cell, headers=proof),
        await ewa.http.put(
            f"{B}/plan/yearly-total", json={**cell, "yearly_total": "1200"}, headers=proof
        ),
        await ewa.http.delete(f"{B}/plan/{food}/2026", headers=proof),
    ):
        assert response.status_code == 404, response.text
    still = await jan.http.get(f"{B}/", params={"year": 2026, "month": 3})
    assert [Decimal(b["amount"]) for b in still.json()] == [Decimal("100.00")]


async def test_a_small_yearly_total_never_splits_below_zero(api_client: AsyncClient) -> None:
    """Covers: KAL-BUD-023"""
    small = await _expense(api_client, "Drobne")
    year = {"category_id": small, "year": 2026}

    split = await api_client.put(f"{B}/plan/yearly-total", json={**year, "yearly_total": "0.18"})

    assert split.status_code == 200, split.text
    expected = ["0.01"] * 6 + ["0.02"] * 6
    assert [Decimal(m) for m in split.json()["months"]] == [Decimal(m) for m in expected]
    tiny = await api_client.put(f"{B}/plan/yearly-total", json={**year, "yearly_total": "0.06"})
    assert (tiny.status_code, _refusal(tiny)["field"]) == (422, "yearly_total")
    assert await _month(api_client, 2026, 12) == {small: Decimal("0.02")}


async def test_the_page_routes_need_a_sign_in(api_client_unauth: AsyncClient) -> None:
    for path in ("/plan?years=2026", "/month?year=2026&month=1", "/period"):
        assert (await api_client_unauth.get(f"{B}{path}")).status_code == 401
    assert (
        await api_client_unauth.put(
            f"{B}/plan/cell", json={"category_id": 1, "year": 2026, "month": 1, "amount": "1"}
        )
    ).status_code == 401


@pytest.mark.parametrize(
    ("total", "months"),
    [
        ("1200.00", ["100.00"] * 12),
        ("0.13", ["0.01"] * 11 + ["0.02"]),
        ("100.00", ["8.33"] * 9 + ["8.34", "8.34", "8.35"]),
        ("1000.06", ["83.34"] * 10 + ["83.33"] * 2),
    ],
)
def test_a_yearly_total_splits_to_the_cent(total: str, months: list[str]) -> None:
    parts = split_yearly_total(Decimal(total))
    assert list(parts) == [Decimal(m) for m in months]
    assert sum(parts) == Decimal(total)
