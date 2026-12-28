# SPDX-License-Identifier: AGPL-3.0-or-later
"""``POST /api/v1/forecast/simulation`` — what-if changes laid over a forecast.

Covers: KAL-WIF-001, KAL-WIF-003, KAL-WIF-005, KAL-WIF-007

The naive forecaster is pinned, so no figure depends on whether Prophet is
installed. The account's history is flat (as much in as out every day), so its
forecast is a flat line at the balance and the literals of the scenarios hold.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterator
from typing import Any

import pytest
from httpx import AsyncClient

import kaleta.services.forecast_service as forecast_module
from kaleta.services.forecast_service import clear_forecast_cache
from kaleta.services.forecasters.naive_forecaster import NaiveForecaster
from tests.integration.browser_sessions import ACCOUNTS, Browser, World
from tests.integration.conftest import ACCOUNT_PAYLOAD, create_account, create_category

SIMULATION = "/api/v1/forecast/simulation"
TODAY = datetime.date.today().isoformat()


@pytest.fixture(autouse=True)
def _naive_and_clean_cache(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    clear_forecast_cache()
    monkeypatch.setattr(forecast_module, "get_forecaster", NaiveForecaster)
    monkeypatch.setattr(forecast_module, "active_forecaster_model", lambda: "naive")
    yield
    clear_forecast_cache()


async def _flat_account(client: AsyncClient, balance: str = "40000.00") -> int:
    """'mKonto' with 100.00 in and 100.00 out on each of the last 20 days."""
    account = (await create_account(client, name="mKonto", balance=balance))["id"]
    salary = (await create_category(client, name="Pensja", type="income"))["id"]
    food = (await create_category(client, name="Jedzenie", type="expense"))["id"]
    today = datetime.date.today()
    for n in range(20):
        day = (today - datetime.timedelta(days=n)).isoformat()
        for kind, cat in (("income", salary), ("expense", food)):
            resp = await client.post(
                "/api/v1/transactions/",
                json={
                    "account_id": account,
                    "category_id": cat,
                    "amount": "100.00",
                    "type": kind,
                    "date": day,
                },
            )
            assert resp.status_code == 201, resp.text
    return account


async def _simulate(client: AsyncClient, **body: Any) -> dict[str, Any]:
    resp = await client.post(SIMULATION, json=body)
    assert resp.status_code == 200, resp.text
    answer: dict[str, Any] = resp.json()
    return answer


def _one_off(amount: str, label: str = "Sofa") -> dict[str, str]:
    return {"kind": "one_off", "label": label, "start_date": TODAY, "amount": amount}


async def test_without_changes_the_verdict_is_the_baseline(api_client: AsyncClient) -> None:
    """Covers: KAL-WIF-005"""
    account = await _flat_account(api_client)
    body = await _simulate(api_client, account_id=account, horizon_months=3)
    assert (body["account_name"], body["insufficient_data"]) == ("mKonto", False)
    assert body["horizon_months"] == 3
    assert body["baseline"] == []
    assert body["scenarios"] == []
    verdict = body["verdict"]
    assert verdict["balance_before"] == verdict["balance_after"]
    assert verdict["outcome"] == "stays_positive"
    assert sum(1 for p in body["points"] if p["is_forecast"]) == 90


async def test_a_model_that_fails_is_a_refusal(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-FCT-015 — what-ifs over a failed model are refused, not drawn flat."""
    account = await _flat_account(api_client)

    class Broken(NaiveForecaster):
        def run(self, running: dict[datetime.date, float], horizon_days: int) -> Any:
            return None

    monkeypatch.setattr(forecast_module, "get_forecaster", Broken)
    resp = await api_client.post(
        SIMULATION, json={"account_id": account, "horizon_months": 3, "deltas": [_one_off("900")]}
    )
    error = resp.json()["error"]
    assert (resp.status_code, error["code"], error["message_key"]) == (
        503,
        "forecast_unavailable",
        "forecast.unavailable",
    )


async def test_a_one_off_lowers_the_horizon_by_its_amount(api_client: AsyncClient) -> None:
    """Covers: KAL-WIF-005 — exactly 1000.00 lower; the pin sits on the line."""
    account = await _flat_account(api_client)
    body = await _simulate(api_client, account_id=account, deltas=[_one_off("-1000")])
    verdict = body["verdict"]
    before, after = float(verdict["balance_before"]), float(verdict["balance_after"])
    assert round(before - after, 2) == 1000.00
    assert len(body["baseline"]) == 360
    [pin] = body["scenarios"]
    assert (pin["label"], pin["amount"]) == ("Sofa", "-1000.00")
    assert float(pin["pin_value"]) == after


async def test_a_new_monthly_bill_runs_the_balance_out(api_client: AsyncClient) -> None:
    """Covers: KAL-WIF-003"""
    account = await _flat_account(api_client, balance="30000.00")
    rent = {
        "kind": "recurring",
        "label": "Czynsz",
        "start_date": TODAY,
        "amount": "-4000",
        "cadence": "monthly",
    }
    body = await _simulate(api_client, account_id=account, deltas=[rent])
    verdict = body["verdict"]
    assert verdict["outcome"] == "goes_negative"
    assert verdict["first_negative_before"] is None
    assert verdict["first_negative_after"] is not None
    assert verdict["monthly_delta"] == "-4000.00"


async def test_an_income_cut_is_read_against_this_accounts_income(api_client: AsyncClient) -> None:
    """Covers: KAL-WIF-001 — 2000.00 in the last 90 days is 666.67 a month; -30% of it."""
    account = await _flat_account(api_client)
    cut = {"kind": "income_change", "label": "Obniżka", "start_date": TODAY, "percent": "-30"}
    verdict = (await _simulate(api_client, account_id=account, deltas=[cut]))["verdict"]
    assert verdict["monthly_delta"] == "-200.00"
    assert float(verdict["balance_after"]) < float(verdict["balance_before"])


async def test_too_short_a_history_has_no_verdict(api_client: AsyncClient) -> None:
    """Covers: KAL-WIF-004"""
    account = (await create_account(api_client, name="Nowe konto"))["id"]
    body = await _simulate(api_client, account_id=account, deltas=[_one_off("-10")])
    assert (body["insufficient_data"], body["verdict"], body["points"]) == (True, None, [])


async def test_an_income_cut_past_everything_is_refused_at_its_field(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-WIF-007"""
    cut = {"kind": "income_change", "label": "Za dużo", "start_date": TODAY, "percent": "-150"}
    resp = await api_client.post(SIMULATION, json={"deltas": [_one_off("-1"), cut]})
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert (error["field"], error["message_key"]) == ("deltas.1.percent", "scenarios.bad_percent")


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"horizon_months": 0}, "horizon_months"),
        ({"horizon_months": 25}, "horizon_months"),
        ({"account_id": 0}, "account_id"),
        ({"deltas": [_one_off("-1")] * 51}, "deltas"),
        ({"deltas": [_one_off("-1", label="   ")]}, "deltas.0.label"),
        ({"deltas": [_one_off("-1", label="x" * 101)]}, "deltas.0.label"),
        ({"deltas": [_one_off("1e20")]}, "deltas.0.amount"),
        ({"deltas": [_one_off("NaN")]}, "deltas.0.amount"),
        ({"deltas": [{**_one_off("-1"), "cadence": "monthly"}]}, "deltas.0"),
    ],
)
async def test_a_request_out_of_bounds_is_422(
    api_client: AsyncClient, body: dict[str, Any], field: str
) -> None:
    """Covers: KAL-WIF-007"""
    resp = await api_client.post(SIMULATION, json=body)
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"].get("field") == field


async def test_an_unknown_account_is_404(api_client: AsyncClient) -> None:
    """Covers: KAL-WIF-001"""
    resp = await api_client.post(SIMULATION, json={"account_id": 999999})
    assert (resp.status_code, resp.json()["error"]["field"]) == (404, "account_id")


async def test_another_familys_account_is_404(world: World) -> None:
    """Covers: KAL-WIF-001 — ids are counted per family: theirs is the third, ours the first."""
    ours, theirs = world.new_browser(), world.new_browser()
    await ours.sign_in(world.kowalscy)
    await theirs.sign_in(world.nowakowie)
    for name in ("Gotówka", "Oszczędności", "Konto Nowaków"):
        their_account = await _add_account(theirs, name)
    await _add_account(ours, "mBank")
    resp = await ours.http.post(
        SIMULATION, json={"account_id": their_account}, headers=await ours.proof()
    )
    assert resp.status_code == 404


async def _add_account(browser: Browser, name: str) -> int:
    response = await browser.http.post(
        ACCOUNTS, json={**ACCOUNT_PAYLOAD, "name": name}, headers=await browser.proof()
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def test_the_simulation_requires_auth(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-WIF-001"""
    assert (await api_client_unauth.post(SIMULATION, json={})).status_code == 401
