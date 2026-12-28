# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/yearly-plans`` gives the Budget Builder, and how it refuses.

Covers: KAL-BBD-003, KAL-BBD-004, KAL-BBD-005, KAL-BBD-006, KAL-BBD-007, KAL-BBD-008,
KAL-SUB-009

Names and amounts are the literals of the KAL-BBD scenarios.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response

from kaleta.exceptions import ValidationError
from kaleta.services.budget_service import BudgetService
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_category

PLANS = "/api/v1/yearly-plans"
YEAR = 2031


def _plan(**lines: list[dict[str, Any]]) -> dict[str, Any]:
    return {"year": YEAR, **lines}


def _error(response: Response) -> tuple[int, str | None, str | None]:
    error: dict[str, Any] = response.json()["error"]
    return response.status_code, error.get("message_key"), error.get("field")


async def _budgets(client: AsyncClient, month: int) -> list[tuple[int, str]]:
    response = await client.get("/api/v1/budgets/", params={"year": YEAR, "month": month})
    return [(b["category_id"], b["amount"]) for b in response.json()]


async def _fuel(client: AsyncClient) -> int:
    category: dict[str, Any] = await create_category(client, name="Paliwo BBD")
    return int(category["id"])


# ── Reading ──────────────────────────────────────────────────────────────────


async def test_an_empty_year_reads_as_an_empty_plan(api_client: AsyncClient) -> None:
    """Covers: KAL-BBD-005"""
    body = (await api_client.get(f"{PLANS}/builder")).json()

    assert body["plan"] == {
        "year": datetime.date.today().year,
        "income_lines": [],
        "fixed_lines": [],
        "variable_lines": [],
        "reserves_lines": [],
    }
    assert body["default_category_id"] is None
    assert body["totals"]["fixed"] == {"pulled": None, "total": "0.00"}


async def test_a_new_variable_line_starts_with_the_first_expense_category(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-BBD-005"""
    await create_category(api_client, name="Pensja", type="income")
    later = await create_category(api_client, name="Zakupy")
    first = await create_category(api_client, name="Auto")

    body = (await api_client.get(f"{PLANS}/builder", params={"year": YEAR})).json()

    assert body["default_category_id"] == first["id"] != later["id"]


async def test_a_pulled_subscription_shows_its_month_and_its_year(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-BBD-003, KAL-SUB-009"""
    created = await api_client.post(
        "/api/v1/subscriptions/",
        json={
            "name": "Domena BBD",
            "amount": "120.00",
            "cadence_days": 365,
            "first_seen_at": f"{YEAR}-01-10",
        },
    )
    assert created.status_code == 201, created.text
    plan = _plan(fixed_lines=[{"name": "Czynsz", "amount": "600.00"}])
    await api_client.post(f"{PLANS}/apply", json=plan)

    body = (await api_client.get(f"{PLANS}/builder", params={"year": YEAR})).json()

    assert body["pulled"]["fixed"] == [
        {
            "source_kind": "subscription",
            "source_id": created.json()["id"],
            "label": "Domena BBD",
            "monthly_amount": "10.00",
            "yearly_amount": "120.00",
            "cadence": "yearly",
            "href": "/wizard/subscriptions",
        }
    ]
    assert body["totals"]["fixed"] == {"pulled": "120.00", "total": "720.00"}


async def test_the_totals_follow_the_lines_being_edited(api_client: AsyncClient) -> None:
    """Covers: KAL-BBD-006"""
    plan = _plan(
        income_lines=[{"name": "Pensja", "amount": "60000"}, {"name": "Premia", "amount": "5000"}],
        fixed_lines=[{"name": "Czynsz", "amount": "1200.50"}],
    )

    response = await api_client.post(f"{PLANS}/totals", json=plan)

    assert response.status_code == 200, response.text
    assert response.json()["income"] == {"pulled": None, "total": "65000.00"}
    assert response.json()["fixed"] == {"pulled": None, "total": "1200.50"}
    stored = (await api_client.get(f"{PLANS}/builder", params={"year": YEAR})).json()
    assert stored["plan"]["income_lines"] == []


# ── The diff and Apply ───────────────────────────────────────────────────────


async def test_the_diff_says_when_there_is_nothing_to_apply(api_client: AsyncClient) -> None:
    """Covers: KAL-BBD-004"""
    fuel = await _fuel(api_client)
    income_only = _plan(income_lines=[{"name": "Pensja", "amount": "60000.00"}])
    empty = (await api_client.post(f"{PLANS}/diff", json=income_only)).json()
    assert (empty["outcome"], empty["added"], empty["unchanged_count"]) == ("empty_plan", [], 0)

    plan = _plan(variable_lines=[{"name": "Paliwo", "amount": "1200.00", "category_id": fuel}])
    first = (await api_client.post(f"{PLANS}/diff", json=plan)).json()
    assert (first["outcome"], len(first["added"]), first["added"][0]["proposed"]) == (
        "changes",
        12,
        "100.00",
    )
    assert await _budgets(api_client, 1) == []

    await api_client.post(f"{PLANS}/apply", json=plan)
    again = (await api_client.post(f"{PLANS}/diff", json=plan)).json()
    assert (again["outcome"], again["unchanged_count"]) == ("nothing_to_change", 12)


async def test_apply_writes_the_plan_and_its_months(api_client: AsyncClient) -> None:
    """Covers: KAL-BBD-005"""
    fuel = await _fuel(api_client)
    plan = _plan(variable_lines=[{"name": " Paliwo ", "amount": "1200", "category_id": fuel}])

    response = await api_client.post(f"{PLANS}/apply", json=plan)

    assert response.status_code == 200, response.text
    assert response.json()["written"] == 12
    assert response.json()["plan"]["variable_lines"] == [
        {"name": "Paliwo", "amount": "1200.00", "category_id": fuel}
    ]
    assert await _budgets(api_client, 1) == [(fuel, "100.00")]
    assert await _budgets(api_client, 12) == [(fuel, "100.00")]


async def test_a_small_line_applies_without_a_month_below_zero(api_client: AsyncClient) -> None:
    """Covers: KAL-BUD-023"""
    fuel = await _fuel(api_client)
    plan = _plan(variable_lines=[{"name": "Drobne", "amount": "0.06", "category_id": fuel}])

    response = await api_client.post(f"{PLANS}/apply", json=plan)

    assert response.status_code == 200, response.text
    assert response.json()["written"] == 6
    assert await _budgets(api_client, 6) == []
    assert await _budgets(api_client, 7) == [(fuel, "0.01")]
    assert await _budgets(api_client, 12) == [(fuel, "0.01")]


async def test_apply_keeps_the_reserve_lines(api_client: AsyncClient) -> None:
    """Covers: KAL-BBD-007"""
    reserve = {"name": "Wakacje", "amount": "3000.00"}
    await api_client.post(f"{PLANS}/apply", json=_plan(reserves_lines=[reserve]))
    read = (await api_client.get(f"{PLANS}/builder", params={"year": YEAR})).json()["plan"]
    read["income_lines"] = [{"name": "Pensja", "amount": "60000.00"}]

    await api_client.post(f"{PLANS}/apply", json=read)

    plan = (await api_client.get(f"{PLANS}/builder", params={"year": YEAR})).json()["plan"]
    assert plan["reserves_lines"] == [reserve]
    assert plan["income_lines"] == [{"name": "Pensja", "amount": "60000.00"}]


async def test_a_failure_half_way_changes_nothing(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-BBD-008"""
    fuel = await _fuel(api_client)
    before = _plan(variable_lines=[{"name": "Paliwo", "amount": "1200.00", "category_id": fuel}])
    await api_client.post(f"{PLANS}/apply", json=before)

    async def _broken(_self: BudgetService, _entries: object) -> int:
        raise ValidationError("The budgets could not be written.")

    monkeypatch.setattr(BudgetService, "bulk_upsert", _broken)
    after = _plan(variable_lines=[{"name": "Paliwo", "amount": "2400.00", "category_id": fuel}])
    response = await api_client.post(f"{PLANS}/apply", json=after)
    monkeypatch.undo()

    assert response.status_code == 422
    plan = (await api_client.get(f"{PLANS}/builder", params={"year": YEAR})).json()["plan"]
    assert plan["variable_lines"][0]["amount"] == "1200.00"
    assert await _budgets(api_client, 1) == [(fuel, "100.00")]


# ── Refusals ─────────────────────────────────────────────────────────────────


_WRONG_AMOUNTS = [
    ({"name": "Pensja", "amount": "-1"}, "income_lines.0.amount", "errors.field.at_least"),
    ({"name": "Pensja", "amount": "abc"}, "income_lines.0.amount", "errors.field.number"),
]
_WRONG_NAMES = [
    ({"name": "  ", "amount": "1.00"}, "income_lines.0.name", "errors.field.blank"),
    ({"name": "x" * 101, "amount": "1.00"}, "income_lines.0.name", "errors.field.too_long"),
]


@pytest.mark.parametrize(
    ("path", "line", "field", "key"),
    [
        *[(path, *wrong) for path in ("totals", "diff", "apply") for wrong in _WRONG_AMOUNTS],
        *[(path, *wrong) for path in ("diff", "apply") for wrong in _WRONG_NAMES],
    ],
)
async def test_a_wrong_line_is_refused_at_its_field(
    api_client: AsyncClient, path: str, line: dict[str, str], field: str, key: str
) -> None:
    """Covers: KAL-BBD-008"""
    response = await api_client.post(f"{PLANS}/{path}", json=_plan(income_lines=[line]))

    assert _error(response) == (422, key, field)


async def test_a_name_not_typed_yet_does_not_hold_the_totals_up(api_client: AsyncClient) -> None:
    """Covers: KAL-BBD-006"""
    plan = _plan(variable_lines=[{"name": " ", "amount": "1200", "category_id": None}])

    response = await api_client.post(f"{PLANS}/totals", json=plan)

    assert response.json()["variable"] == {"pulled": None, "total": "1200.00"}


async def test_a_variable_line_without_its_category_is_refused_there(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-BBD-008"""
    plan = _plan(variable_lines=[{"name": "Paliwo", "amount": "1200", "category_id": None}])

    response = await api_client.post(f"{PLANS}/diff", json=plan)

    assert _error(response) == (422, "errors.field.choose", "variable_lines.0.category_id")


async def test_a_category_that_is_gone_or_for_income_is_refused_at_its_line(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-BBD-008"""
    fuel = await _fuel(api_client)
    salary = await create_category(api_client, name="Pensja", type="income")
    good = {"name": "Paliwo", "amount": "1200.00", "category_id": fuel}

    for path in ("diff", "apply"):
        gone = _plan(variable_lines=[good, {**good, "category_id": 999_999}])
        assert _error(await api_client.post(f"{PLANS}/{path}", json=gone)) == (
            404,
            "errors.category.not_found",
            "variable_lines.1.category_id",
        )
        income = _plan(fixed_lines=[{**good, "category_id": salary["id"]}])
        assert _error(await api_client.post(f"{PLANS}/{path}", json=income)) == (
            422,
            "errors.yearly_plan.category_not_expense",
            "fixed_lines.0.category_id",
        )
    beyond = _plan(variable_lines=[{**good, "category_id": 2**31}])
    assert _error(await api_client.post(f"{PLANS}/apply", json=beyond))[::2] == (
        422,
        "variable_lines.0.category_id",
    )
    assert await _budgets(api_client, 1) == []


async def test_too_many_lines_are_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-BBD-008"""
    lines = [{"name": f"Linia {i}", "amount": "1.00"} for i in range(201)]

    response = await api_client.post(f"{PLANS}/totals", json=_plan(income_lines=lines))

    assert response.status_code == 422


async def test_nobody_signed_out_reads_or_applies_a_plan(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-BBD-008"""
    for response in (
        await api_client_unauth.get(f"{PLANS}/builder"),
        await api_client_unauth.post(f"{PLANS}/totals", json=_plan()),
        await api_client_unauth.post(f"{PLANS}/diff", json=_plan()),
        await api_client_unauth.post(f"{PLANS}/apply", json=_plan()),
    ):
        assert response.status_code == 401


async def test_another_familys_category_is_not_there(world: World) -> None:
    """Covers: KAL-BBD-008"""
    jan = world.new_browser()
    await jan.sign_in(world.kowalscy)
    ewa = world.new_browser()
    await ewa.sign_in(world.nowakowie)
    token = await world.kowalscy.bearer_token()
    category = (
        await jan.http.post(
            "/api/v1/categories/",
            json={"name": "Paliwo BBD", "type": "expense"},
            headers={"Authorization": f"Bearer {token}"},
        )
    ).json()
    line = {"name": "Paliwo", "amount": "1200.00", "category_id": category["id"]}

    proof = await ewa.proof()
    refused = await ewa.http.post(
        f"{PLANS}/apply", json=_plan(variable_lines=[line]), headers=proof
    )

    assert _error(refused) == (404, "errors.category.not_found", "variable_lines.0.category_id")
    builder = (await ewa.http.get(f"{PLANS}/builder", params={"year": YEAR})).json()
    assert builder["plan"]["variable_lines"] == []
