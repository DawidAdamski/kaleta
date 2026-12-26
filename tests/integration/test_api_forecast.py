# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/forecast/balance`` — an account's balance forecast.

Covers: KAL-API-019

The literals of KAL-API-019 (30 points, 20 / 5 distinct days, 404 / 422 / 401).
No test asserts a forecast number: the naive forecaster is pinned so results do
not depend on whether the ``forecast`` extra (Prophet) is installed.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import kaleta.services.forecast_service as forecast_module
from kaleta.api import create_api_router
from kaleta.db.tenant_context import TenantContext
from kaleta.services.forecast_service import ForecastService, clear_forecast_cache
from kaleta.services.forecasters.naive_forecaster import NaiveForecaster
from tests.integration.conftest import create_account, create_category

F = "/api/v1/forecast/balance"
MONEY = re.compile(r"^-?\d+\.\d{2}$")


@pytest.fixture(autouse=True)
def _naive_and_clean_cache(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    clear_forecast_cache()
    monkeypatch.setattr(forecast_module, "get_forecaster", NaiveForecaster)
    monkeypatch.setattr(forecast_module, "active_forecaster_model", lambda: "naive")
    yield
    clear_forecast_cache()


async def _account_with_days(client: AsyncClient, days: int) -> int:
    """'PKO Main' with an income and an expense on ``days`` distinct days in the last 60."""
    account = (await create_account(client, name="PKO Main", balance="5000.00"))["id"]
    salary = (await create_category(client, name="Wynagrodzenie", type="income"))["id"]
    food = (await create_category(client, name="Spożywcze", type="expense"))["id"]
    today = datetime.date.today()
    for n in range(days):
        day = (today - datetime.timedelta(days=2 + n * 2)).isoformat()
        for kind, cat, amount in (("income", salary, "300.00"), ("expense", food, "120.00")):
            resp = await client.post(
                "/api/v1/transactions/",
                json={
                    "account_id": account,
                    "category_id": cat,
                    "amount": amount,
                    "type": kind,
                    "date": day,
                },
            )
            assert resp.status_code == 201, resp.text
    return account


async def _forecast(client: AsyncClient, **params: Any) -> dict[str, Any]:
    resp = await client.get(F, params=params)
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


async def test_forecast_returns_horizon_points_after_history(api_client: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    account = await _account_with_days(api_client, 20)
    body = await _forecast(api_client, account_id=account, horizon_days=30)
    assert (body["account_name"], body["insufficient_data"]) == ("PKO Main", False)
    assert body["forecaster_model"] in {"prophet", "naive"}
    flags = [p["is_forecast"] for p in body["points"]]
    forecast = [p for p in body["points"] if p["is_forecast"]]
    assert len(forecast) == 30
    assert flags == sorted(flags), "history points come first"
    assert flags[0] is False
    dates = [p["date"] for p in body["points"]]
    assert dates == sorted(set(dates)), "dates strictly increase"


async def test_forecast_band_contains_value_and_money_is_decimal_strings(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-API-019"""
    account = await _account_with_days(api_client, 20)
    body = await _forecast(api_client, account_id=account, horizon_days=30)
    for point in body["points"]:
        assert all(MONEY.match(point[k]) for k in ("value", "lower", "upper")), point
    for point in (p for p in body["points"] if p["is_forecast"]):
        assert float(point["lower"]) <= float(point["value"]) <= float(point["upper"]), point
        assert Decimal(point["spread"]) == Decimal(point["upper"]) - Decimal(point["lower"])


async def test_kpis_point_at_last_forecast_day(api_client: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    account = await _account_with_days(api_client, 20)
    body = await _forecast(api_client, account_id=account, horizon_days=30)
    last = body["points"][-1]
    assert body["kpis"]["horizon_date"] == last["date"]
    assert body["kpis"]["predicted"] == last["value"]


async def test_conservative_preset_is_not_above_baseline(api_client: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    account = await _account_with_days(api_client, 20)
    base = await _forecast(api_client, account_id=account, horizon_days=30)
    low = await _forecast(api_client, account_id=account, horizon_days=30, preset="conservative")
    assert low["preset"] == "conservative"
    baseline = {p["date"]: float(p["value"]) for p in base["points"] if p["is_forecast"]}
    conservative = {p["date"]: float(p["value"]) for p in low["points"] if p["is_forecast"]}
    assert conservative.keys() == baseline.keys()
    assert all(conservative[d] <= baseline[d] for d in baseline)


async def test_all_accounts_when_account_id_omitted(api_client: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    await _account_with_days(api_client, 20)
    body = await _forecast(api_client, horizon_days=30)
    assert (body["account_name"], body["account_id"]) == ("All accounts", None)


async def test_insufficient_history_is_200_with_flag(api_client: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    account = await _account_with_days(api_client, 5)
    body = await _forecast(api_client, account_id=account, horizon_days=30)
    assert (body["insufficient_data"], body["points"], body["kpis"]) == (True, [], None)


async def test_unknown_account_is_404(api_client: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    resp = await api_client.get(F, params={"account_id": 999999})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


async def test_horizon_out_of_range_is_422(api_client: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    zero = await api_client.get(F, params={"horizon_days": 0})
    over = await api_client.get(F, params={"horizon_days": 721})
    assert [zero.status_code, over.status_code] == [422, 422]


async def test_forecast_requires_auth(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-API-019"""
    assert (await api_client_unauth.get(F)).status_code == 401


async def test_forecast_cache_is_per_family(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two families asking for the same account id each get their own forecast run.

    Covers: KAL-API-019
    """
    account = await _account_with_days(api_client, 20)
    runs: list[int] = []

    class CountingForecaster(NaiveForecaster):
        def run(self, running: dict[datetime.date, float], horizon_days: int) -> Any:
            runs.append(horizon_days)
            return super().run(running, horizon_days)

    monkeypatch.setattr(forecast_module, "get_forecaster", CountingForecaster)
    family: list[TenantContext] = [TenantContext(tenant_id=1, schema="t_0123456789ab")]
    monkeypatch.setattr(forecast_module, "current_tenant", lambda: family[0])
    service = ForecastService(session)

    await service.forecast_account(account, 30)
    family[0] = TenantContext(tenant_id=2, schema="t_ba9876543210")
    await service.forecast_account(account, 30)
    assert len(runs) == 2, "the second family is a cache miss"
    family[0] = TenantContext(tenant_id=1, schema="t_0123456789ab")
    await service.forecast_account(account, 30)
    assert len(runs) == 2, "a repeat for the first family is a cache hit"


def test_openapi_lists_forecast_operation_with_summary() -> None:
    """Covers: KAL-API-019"""
    app = FastAPI()
    app.include_router(create_api_router())
    assert app.openapi()["paths"][F]["get"].get("summary")


# ── POST /forecast/view: what the Forecast page draws ────────────────────────

VIEW = "/api/v1/forecast/view"


async def _view(client: AsyncClient, **body: Any) -> dict[str, Any]:
    resp = await client.post(VIEW, json=body)
    assert resp.status_code == 200, resp.text
    answer: dict[str, Any] = resp.json()
    return answer


async def test_a_what_if_lifts_the_figures_by_its_amount(api_client: AsyncClient) -> None:
    """Covers: KAL-FCT-011, KAL-FCT-013"""
    account = await _account_with_days(api_client, 20)
    before = await _view(api_client, account_id=account, horizon_days=30)
    when = before["default_scenario_date"]
    scenario = {"label": "Premia", "date": when, "amount": "5000"}
    after = await _view(api_client, account_id=account, horizon_days=30, scenarios=[scenario])

    lift = {
        key: Decimal(after["kpis"][key]) - Decimal(before["kpis"][key])
        for key in ("predicted", "change", "confidence")
    }
    assert lift == {
        "predicted": Decimal("5000.00"),
        "change": Decimal("5000.00"),
        "confidence": Decimal("0.00"),
    }
    assert after["scenarios"] == [
        {
            "label": "Premia",
            "date": when,
            "amount": "5000.00",
            "pin_value": next(p["value"] for p in after["points"] if p["date"] == when),
        }
    ]


async def test_the_view_lists_the_first_days_and_the_planned_items(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-FCT-001"""
    account = await _account_with_days(api_client, 20)
    rent = (await create_category(api_client, name="Czynsz", type="expense"))["id"]
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    plan = await api_client.post(
        "/api/v1/planned-transactions/",
        json={
            "name": "Czynsz 10/2026",
            "amount": "2400.00",
            "type": "expense",
            "account_id": account,
            "category_id": rent,
            "frequency": "monthly",
            "start_date": tomorrow.isoformat(),
        },
    )
    assert plan.status_code == 201, plan.text

    body = await _view(api_client, account_id=account, horizon_days=30)
    forecast = [p for p in body["points"] if p["is_forecast"]]
    # 20 days with rows, and today, quiet, where the actual line ends.
    assert (body["horizon_days"], body["history_days"]) == (30, 21)
    assert body["upcoming"] == forecast[:14]
    assert body["planned"] == [
        {
            "date": tomorrow.isoformat(),
            "name": "Czynsz 10/2026",
            "category_name": "Czynsz",
            "type": "expense",
            "signed_amount": "-2400.00",
        }
    ]
    assert body["baseline"] == []


async def test_a_preset_brings_the_reference_line(api_client: AsyncClient) -> None:
    """Covers: KAL-FCT-012"""
    account = await _account_with_days(api_client, 20)
    body = await _view(api_client, account_id=account, horizon_days=30, preset="conservative")
    forecast = [p for p in body["points"] if p["is_forecast"]]
    assert [p["date"] for p in body["baseline"]] == [p["date"] for p in forecast]
    assert all(
        Decimal(low["value"]) <= Decimal(ref["value"])
        for low, ref in zip(forecast, body["baseline"], strict=True)
    )


async def test_the_chart_can_ask_for_less_history(api_client: AsyncClient) -> None:
    """Covers: KAL-FCT-001 — the chart draws a window; the model learns from it all."""
    account = await _account_with_days(api_client, 20)
    full = await _view(api_client, account_id=account, horizon_days=30)
    short = await _view(api_client, account_id=account, horizon_days=30, shown_history_days=14)
    first = (datetime.date.today() - datetime.timedelta(days=14)).isoformat()
    history = [p for p in short["points"] if not p["is_forecast"]]
    assert history
    assert all(p["date"] >= first for p in history)
    assert [p for p in full["points"] if p["date"] >= first] == short["points"]
    assert (short["history_days"], short["kpis"]) == (full["history_days"], full["kpis"])


async def test_a_row_dated_ahead_moves_the_forecast_not_the_history(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-FCT-014 — the actual line ends today, where the chart marks it."""
    account = await _account_with_days(api_client, 20)
    before = await _view(api_client, account_id=account, horizon_days=30)
    food = (await create_category(api_client, name="Opony", type="expense"))["id"]
    ahead = datetime.date.today() + datetime.timedelta(days=3)
    resp = await api_client.post(
        "/api/v1/transactions/",
        json={
            "account_id": account,
            "category_id": food,
            "amount": "500.00",
            "type": "expense",
            "date": ahead.isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    after = await _view(api_client, account_id=account, horizon_days=30)

    today = datetime.date.today().isoformat()
    history = [p["date"] for p in after["points"] if not p["is_forecast"]]
    forecast = [p["date"] for p in after["points"] if p["is_forecast"]]
    assert (history[-1], forecast[0] > today) == (today, True)
    assert after["kpis"]["balance_today"] == before["kpis"]["balance_today"]
    moved = {
        p["date"]: Decimal(p["value"]) - Decimal(q["value"])
        for p, q in zip(after["points"], before["points"], strict=True)
    }
    assert {d for d, delta in moved.items() if delta} == {
        d for d in moved if d >= ahead.isoformat()
    }
    assert {moved[d] for d in moved if d >= ahead.isoformat()} == {Decimal("-500.00")}


async def test_the_view_says_when_history_is_too_short(api_client: AsyncClient) -> None:
    """Covers: KAL-FCT-007"""
    account = await _account_with_days(api_client, 5)
    body = await _view(api_client, account_id=account, horizon_days=30)
    assert (body["insufficient_data"], body["points"], body["kpis"], body["upcoming"]) == (
        True,
        [],
        None,
        [],
    )


async def test_a_model_that_fails_is_a_refusal(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-FCT-015 — a failed model is not called a short history."""
    account = await _account_with_days(api_client, 20)

    class Broken(NaiveForecaster):
        def run(self, running: dict[datetime.date, float], horizon_days: int) -> Any:
            return None

    monkeypatch.setattr(forecast_module, "get_forecaster", Broken)
    resp = await api_client.post(VIEW, json={"account_id": account, "horizon_days": 30})
    error = resp.json()["error"]
    assert (resp.status_code, error["code"], error["message_key"]) == (
        503,
        "forecast_unavailable",
        "forecast.unavailable",
    )


@pytest.mark.parametrize(
    "body",
    [
        {"horizon_days": 45},
        {"preset": "reckless"},
        {"account_id": 0},
        {"account_id": 2**31},
        {"scenarios": [{"label": " ", "date": "2026-10-01", "amount": "1"}]},
        {"scenarios": [{"label": "x" * 101, "date": "2026-10-01", "amount": "1"}]},
        {"scenarios": [{"label": "Premia", "date": "2026-13-01", "amount": "1"}]},
        {"scenarios": [{"label": "Premia", "date": "2026-10-01", "amount": "dużo"}]},
        {"scenarios": [{"label": "Premia", "date": "2026-10-01", "amount": "1e20"}]},
        {"scenarios": [{"label": "P", "date": "2026-10-01", "amount": "1"}] * 51},
        {"shown_history_days": 13},
        {"shown_history_days": 366},
    ],
)
async def test_a_view_request_out_of_bounds_is_422(
    api_client: AsyncClient, body: dict[str, Any]
) -> None:
    """Covers: KAL-FCT-011"""
    assert (await api_client.post(VIEW, json=body)).status_code == 422


async def test_the_view_of_an_unknown_account_is_404(api_client: AsyncClient) -> None:
    """Covers: KAL-FCT-001"""
    resp = await api_client.post(VIEW, json={"account_id": 999999})
    assert (resp.status_code, resp.json()["error"]["field"]) == (404, "account_id")


async def test_the_view_requires_auth(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-FCT-001"""
    assert (await api_client_unauth.post(VIEW, json={})).status_code == 401
