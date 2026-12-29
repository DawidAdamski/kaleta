# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/dashboard/*`` of the money widgets, and the safe-to-spend bar.

Covers: KAL-DSH-024, KAL-DSH-025, KAL-DSH-026, KAL-DSH-027, KAL-DSH-028, KAL-DSH-029

Amounts are literals. Each test starts from an empty family.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterator
from unittest.mock import patch

import pytest
from httpx import AsyncClient

from kaleta.services.forecast_service import clear_forecast_cache
from kaleta.services.forecasters import NaiveForecaster
from tests.integration.conftest import create_account, create_category

D = "/api/v1/dashboard"
TODAY = datetime.date.today()


def _months_back(count: int) -> str:
    """The 10th of the month ``count`` months before this one."""
    index = TODAY.year * 12 + TODAY.month - 1 - count
    return datetime.date(index // 12, index % 12 + 1, 10).isoformat()


async def _book(
    client: AsyncClient, account: int, category: int, amount: str, kind: str, day: str
) -> None:
    resp = await client.post(
        "/api/v1/transactions/",
        json={
            "account_id": account,
            "category_id": category,
            "amount": amount,
            "type": kind,
            "date": day,
        },
    )
    assert resp.status_code == 201, resp.text


async def _categories(client: AsyncClient) -> tuple[int, int]:
    salary = (await create_category(client, name="Pensja", type="income"))["id"]
    food = (await create_category(client, name="Jedzenie", type="expense"))["id"]
    return salary, food


async def test_the_balance_card_names_the_largest_accounts(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-025"""
    salary, _food = await _categories(api_client)
    main = await create_account(api_client, name="Konto główne", balance="4000.00")
    await create_account(api_client, name="Karta kredytowa", type="credit", balance="-4000.00")
    await create_account(api_client, name="Oszczędności", balance="3000.00")
    await create_account(api_client, name="Portfel", balance="100.00")
    await create_account(api_client, name="Skarbonka", balance="50.00")
    await _book(api_client, main["id"], salary, "1000.00", "income", TODAY.isoformat())

    body = (await api_client.get(f"{D}/balance")).json()

    assert body["total"] == "4150.00"
    # By size: the card's debt is as large as the main account's money.
    assert [(a["name"], a["balance"]) for a in body["accounts"]] == [
        ("Konto główne", "5000.00"),
        ("Karta kredytowa", "-4000.00"),
        ("Oszczędności", "3000.00"),
    ]
    assert (body["other_count"], body["other_total"]) == (2, "150.00")
    reference = (TODAY - datetime.timedelta(days=30)).isoformat()
    # 1000.00 on 3150.00 thirty days ago.
    assert body["delta"] == {
        "absolute": "1000.00",
        "percent": "31.75",
        "reference_date": reference,
        "trend": "up",
    }


async def test_an_empty_family_has_no_balance_change(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-025"""
    body = (await api_client.get(f"{D}/balance")).json()
    assert body == {
        "total": "0.00",
        "delta": None,
        "accounts": [],
        "other_count": 0,
        "other_total": "0.00",
    }


async def test_the_month_card_fills_its_bar_to_the_kept_share(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-026"""
    salary, food = await _categories(api_client)
    account = (await create_account(api_client, name="Konto", balance="0.00"))["id"]
    today = TODAY.isoformat()

    empty = (await api_client.get(f"{D}/month")).json()
    assert (empty["rate_pct"], empty["fill_pct"], empty["meets_target"]) == (None, "0.00", False)

    await _book(api_client, account, salary, "5000.00", "income", today)
    await _book(api_client, account, food, "4000.00", "expense", today)
    body = (await api_client.get(f"{D}/month", params={"currency": "PLN"})).json()

    assert (body["year"], body["month"]) == (TODAY.year, TODAY.month)
    assert (body["income"], body["expenses"], body["net"]) == ("5000.00", "4000.00", "1000.00")
    assert (body["rate_pct"], body["fill_pct"], body["target_pct"]) == ("20.0", "20.00", "20")
    assert body["meets_target"] is True
    assert body["net_worth"] == "1000.00"

    await _book(api_client, account, food, "2000.00", "expense", today)
    over = (await api_client.get(f"{D}/month")).json()
    # Kept -20%: the bar is empty, not drawn backwards.
    assert (over["rate_pct"], over["fill_pct"], over["meets_target"]) == ("-20.0", "0.00", False)


async def test_the_watch_figures_average_the_whole_months(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-027"""
    salary, food = await _categories(api_client)
    account = (await create_account(api_client, name="Konto", balance="0.00"))["id"]
    await _book(api_client, account, salary, "1000.00", "income", _months_back(1))
    await _book(api_client, account, food, "800.00", "expense", _months_back(1))
    await _book(api_client, account, salary, "2000.00", "income", _months_back(2))
    await _book(api_client, account, food, "1000.00", "expense", _months_back(2))
    # This month is not over, and a month without income has no rate: neither counts.
    await _book(api_client, account, food, "300.00", "expense", _months_back(3))
    await _book(api_client, account, salary, "100.00", "income", TODAY.isoformat())
    await _book(api_client, account, food, "1000.00", "expense", TODAY.isoformat())

    body = (await api_client.get(f"{D}/watch")).json()

    # (20% + 50%) / 2
    assert body == {
        "net_worth": "0.00",
        "savings_rate_pct": "35.0",
        "target_pct": "20",
        "emergency_cover_months": None,
    }


async def test_no_rated_month_means_no_savings_rate(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-027"""
    body = (await api_client.get(f"{D}/watch")).json()
    assert (body["savings_rate_pct"], body["emergency_cover_months"]) == (None, None)


@pytest.fixture
def naive_forecast() -> Iterator[None]:
    """The seasonal-naive model, so that the prediction is a figure to check."""
    clear_forecast_cache()
    with (
        patch("kaleta.services.forecast_service.get_forecaster", return_value=NaiveForecaster()),
        patch("kaleta.services.forecast_service.active_forecaster_model", return_value="naive"),
    ):
        yield
    clear_forecast_cache()


async def test_the_prediction_is_the_balance_in_30_days(
    api_client: AsyncClient, naive_forecast: None
) -> None:
    """Covers: KAL-DSH-028"""
    none_yet = (await api_client.get(f"{D}/prediction")).json()
    assert none_yet == {"as_of": TODAY.isoformat(), "balance_30d": None}

    salary, _food = await _categories(api_client)
    account = (await create_account(api_client, name="Konto", balance="0.00"))["id"]
    for back in range(20):
        day = (TODAY - datetime.timedelta(days=back)).isoformat()
        await _book(api_client, account, salary, "10.00", "income", day)
    clear_forecast_cache()

    body = (await api_client.get(f"{D}/prediction")).json()

    # 200.00 today, and 10.00 a day for 30 days more.
    assert body == {"as_of": TODAY.isoformat(), "balance_30d": "500.00"}


async def test_the_safe_to_spend_bar_is_three_shares(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-029"""
    path = "/api/v1/reports/safe-to-spend"
    assert (await api_client.get(path)).json()["bar"] is None

    salary, food = await _categories(api_client)
    account = (await create_account(api_client, name="Konto", balance="0.00"))["id"]
    await _book(api_client, account, salary, "6000.00", "income", TODAY.isoformat())
    await _book(api_client, account, food, "1500.00", "expense", TODAY.isoformat())
    assert (await api_client.get(path)).json()["bar"] == {
        "committed_pct": "0.0000",
        "spent_pct": "25.0000",
        "free_pct": "75.0000",
        "free_shown": "4500.00",
    }

    await _book(api_client, account, food, "5000.00", "expense", TODAY.isoformat())
    over = (await api_client.get(path)).json()
    # 500.00 over: the bar is all spent, and shows no free money rather than less than none.
    assert over["free"] == "-500.00"
    assert over["bar"] == {
        "committed_pct": "0.0000",
        "spent_pct": "100.0000",
        "free_pct": "0.0000",
        "free_shown": "0.00",
    }


async def test_the_net_worth_trend_is_twelve_months(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-024"""
    await create_account(api_client, name="Konto", balance="1234.50")

    body = (await api_client.get(f"{D}/net-worth-trend", params={"currency": "PLN"})).json()

    assert body["default_currency"] == "PLN"
    assert len(body["history"]) == 12
    last = body["history"][-1]
    assert (last["year"], last["month"], last["net_worth"]) == (TODAY.year, TODAY.month, "1234.50")


async def test_the_currency_is_three_capital_letters(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-026"""
    for path in ("month", "watch", "net-worth-trend"):
        resp = await api_client.get(f"{D}/{path}", params={"currency": "pln"})
        assert resp.status_code == 422, path


async def test_the_money_widgets_need_a_signed_in_member(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-DSH-025, KAL-DSH-026, KAL-DSH-027, KAL-DSH-028"""
    for path in ("balance", "month", "watch", "prediction", "net-worth-trend"):
        resp = await api_client_unauth.get(f"{D}/{path}")
        assert (resp.status_code, resp.json()["error"]["code"]) == (401, "unauthorized"), path
