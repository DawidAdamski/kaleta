# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/dashboard/layout`` keeps for a member, and what it gives back.

Covers: KAL-DSH-001, KAL-DSH-002, KAL-DSH-003, KAL-DSH-004, KAL-DSH-007, KAL-DSH-008
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import create_account, create_category

LAYOUT = "/api/v1/dashboard/layout"
RESET = "/api/v1/dashboard/layout/reset"
WATCH = "/api/v1/dashboard/watch"

#: The dashboard a member starts with (artboard `1c`), in its order and sizes.
DEFAULT = [
    {"id": "balance_card", "cols": 2, "rows": 2},
    {"id": "month_card", "cols": 2, "rows": 2},
    {"id": "wizard_actions", "cols": 4, "rows": 1},
    {"id": "cashflow_chart", "cols": 4, "rows": 2},
    {"id": "budget_variance_month", "cols": 2, "rows": 2},
    {"id": "top_merchants", "cols": 2, "rows": 2},
    {"id": "ytd_summary", "cols": 2, "rows": 2},
    {"id": "upcoming_planned", "cols": 2, "rows": 2},
    {"id": "largest_transactions", "cols": 2, "rows": 2},
    {"id": "savings_rate_trend", "cols": 4, "rows": 2},
    {"id": "quick_actions", "cols": 4, "rows": 1},
    {"id": "recent_transactions", "cols": 4, "rows": 2},
    {"id": "net_worth_trend", "cols": 4, "rows": 2},
]

LEGACY_KPIS = [
    "total_balance",
    "month_income",
    "month_expenses",
    "month_net",
    "predicted_30d",
    "net_worth",
    "savings_rate_kpi",
]


def _ids(body: dict[str, Any]) -> list[str]:
    return [entry["id"] for entry in body["entries"]]


def _without(widget_id: str) -> list[dict[str, Any]]:
    return [entry for entry in DEFAULT if entry["id"] != widget_id]


async def _put(client: AsyncClient, entries: list[dict[str, Any]]) -> dict[str, Any]:
    response = await client.put(LAYOUT, json={"entries": entries})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_a_member_starts_with_the_default_dashboard(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-008"""
    body = (await api_client.get(LAYOUT)).json()

    assert body["entries"] == DEFAULT
    assert body["today"] == datetime.date.today().isoformat()
    offered = [widget["id"] for widget in body["catalogue"]]
    assert len(offered) == 15
    assert set(LEGACY_KPIS).isdisjoint(offered)
    assert "safe_to_spend" in offered
    cashflow = next(w for w in body["catalogue"] if w["id"] == "cashflow_chart")
    assert cashflow["title_key"] == "dashboard_widgets.cashflow_chart"
    assert cashflow["default_size"] == {"cols": 4, "rows": 2}
    assert cashflow["allowed_sizes"] == [
        {"cols": 2, "rows": 2},
        {"cols": 4, "rows": 2},
        {"cols": 4, "rows": 3},
    ]


async def test_the_phone_leads_with_the_hero_and_stacks_bands(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-007

    The hero is not on the default grid, and leads the phone anyway; the Watch
    band holds no widget and is there all the same.
    """
    body = (await api_client.get(LAYOUT)).json()

    assert [(band["band"], band["widgets"]) for band in body["bands"]] == [
        ("now", ["safe_to_spend", "wizard_actions", "quick_actions"]),
        (
            "month",
            [
                "balance_card",
                "month_card",
                "cashflow_chart",
                "budget_variance_month",
                "top_merchants",
                "ytd_summary",
                "upcoming_planned",
                "largest_transactions",
                "savings_rate_trend",
                "net_worth_trend",
            ],
        ),
        ("watch", []),
        ("latest", ["recent_transactions"]),
    ]
    assert body["bands"][1]["title_key"] == "dashboard.band_month"


async def test_a_saved_order_and_size_are_kept(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-008"""
    entries = [
        {"id": "cashflow_chart", "cols": 2, "rows": 2},
        {"id": "balance_card", "cols": 4, "rows": 2},
        {"id": "safe_to_spend"},
    ]

    saved = await _put(api_client, entries)

    expected = [
        {"id": "cashflow_chart", "cols": 2, "rows": 2},
        {"id": "balance_card", "cols": 4, "rows": 2},
        {"id": "safe_to_spend", "cols": 2, "rows": 2},
    ]
    assert saved["entries"] == expected
    assert (await api_client.get(LAYOUT)).json()["entries"] == expected
    # The hero is on the grid now, so the phone has it once, where the grid has it.
    assert saved["bands"][0]["widgets"] == ["safe_to_spend"]


async def test_a_size_a_widget_may_not_take_is_its_default(api_client: AsyncClient) -> None:
    """A wrong size never makes a widget disappear; a second copy is left out."""
    saved = await _put(
        api_client,
        [
            {"id": "quick_actions", "cols": 2, "rows": 2},
            {"id": "top_merchants", "cols": 2, "rows": 2},
            {"id": "top_merchants", "cols": 4, "rows": 2},
        ],
    )

    assert saved["entries"] == [
        {"id": "quick_actions", "cols": 4, "rows": 1},
        {"id": "top_merchants", "cols": 2, "rows": 2},
    ]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"entries": []}, "entries"),
        ({"entries": [{"id": "no_such_widget"}]}, "entries"),
        ({"entries": [{"id": "ytd_summary", "cols": 5, "rows": 2}]}, "entries"),
        ({"entries": [{"id": "ytd_summary"}] * 33}, "entries"),
    ],
)
async def test_a_layout_that_cannot_be_drawn_is_refused(
    api_client: AsyncClient, body: dict[str, Any], field: str
) -> None:
    before = (await api_client.get(LAYOUT)).json()["entries"]

    response = await api_client.put(LAYOUT, json=body)

    assert response.status_code == 422, response.text
    assert field in str(response.json()["error"].get("field") or response.json())
    assert (await api_client.get(LAYOUT)).json()["entries"] == before


async def test_an_empty_layout_is_refused_in_the_members_words(api_client: AsyncClient) -> None:
    response = await api_client.put(LAYOUT, json={"entries": []})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["message_key"] == "dashboard_widgets.min_one"
    assert error["field"] == "entries"


async def test_the_seven_kpi_widgets_read_as_the_two_cards(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-004"""
    legacy = [{"id": widget_id, "cols": 2, "rows": 1} for widget_id in LEGACY_KPIS]
    await _put(api_client, [{"id": "cashflow_chart", "cols": 4, "rows": 2}, *legacy])

    first = (await api_client.get(LAYOUT)).json()
    second = (await api_client.get(LAYOUT)).json()

    assert _ids(first) == ["cashflow_chart", "balance_card", "month_card"]
    assert second["entries"] == first["entries"]
    assert first["entries"][1] == {"id": "balance_card", "cols": 2, "rows": 2}
    assert all(set(LEGACY_KPIS).isdisjoint(band["widgets"]) for band in first["bands"])


async def test_reset_layout_keeps_the_widgets_that_are_on(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-001"""
    entries = _without("net_worth_trend")
    entries = [
        {"id": "cashflow_chart", "cols": 2, "rows": 2},
        *[entry for entry in entries if entry["id"] != "cashflow_chart"],
    ]
    await _put(api_client, entries)

    response = await api_client.post(RESET, json={"kind": "layout"})

    assert response.status_code == 200, response.text
    assert response.json()["entries"] == _without("net_worth_trend")
    assert (await api_client.get(LAYOUT)).json()["entries"] == _without("net_worth_trend")


async def test_reset_layout_puts_extra_widgets_after_the_default_ones(
    api_client: AsyncClient,
) -> None:
    await _put(
        api_client,
        [
            {"id": "credit_utilization", "cols": 4, "rows": 2},
            {"id": "ytd_summary", "cols": 4, "rows": 2},
            {"id": "safe_to_spend"},
            {"id": "balance_card"},
        ],
    )

    reset = (await api_client.post(RESET, json={"kind": "layout"})).json()

    assert reset["entries"] == [
        {"id": "balance_card", "cols": 2, "rows": 2},
        {"id": "ytd_summary", "cols": 2, "rows": 2},
        {"id": "credit_utilization", "cols": 2, "rows": 2},
        {"id": "safe_to_spend", "cols": 2, "rows": 2},
    ]


async def test_reset_layout_honours_what_the_dialog_has_ticked(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-003"""
    enabled = [entry["id"] for entry in _without("net_worth_trend")]

    response = await api_client.post(RESET, json={"kind": "layout", "enabled": enabled})

    assert response.json()["entries"] == _without("net_worth_trend")


async def test_reset_layout_with_nothing_ticked_is_refused(api_client: AsyncClient) -> None:
    response = await api_client.post(RESET, json={"kind": "layout", "enabled": []})

    assert response.status_code == 422
    assert response.json()["error"]["message_key"] == "dashboard_widgets.min_one"
    assert (await api_client.get(LAYOUT)).json()["entries"] == DEFAULT


async def test_reset_widgets_brings_back_the_default_dashboard(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-002"""
    await _put(api_client, [{"id": "cashflow_chart", "cols": 2, "rows": 2}])

    response = await api_client.post(RESET, json={"kind": "widgets"})

    assert response.json()["entries"] == DEFAULT
    assert (await api_client.get(LAYOUT)).json()["entries"] == DEFAULT


async def test_an_unknown_reset_is_refused(api_client: AsyncClient) -> None:
    assert (await api_client.post(RESET, json={"kind": "everything"})).status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", LAYOUT, None),
        ("PUT", LAYOUT, {"entries": [{"id": "ytd_summary"}]}),
        ("POST", RESET, {"kind": "widgets"}),
        ("GET", WATCH, None),
    ],
)
async def test_nobody_signed_in_gets_nothing(
    api_client_unauth: AsyncClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    assert (await api_client_unauth.request(method, path, json=body)).status_code == 401


async def test_the_watch_figures_of_an_empty_ledger(api_client: AsyncClient) -> None:
    """Covers: KAL-DSH-007

    No month with income has no savings rate, and no emergency fund no cover:
    the band says nothing rather than a zero nobody has.
    """
    body = (await api_client.get(WATCH, params={"currency": "PLN"})).json()

    assert body["net_worth"] == "0.00"
    assert body["savings_rate_pct"] is None
    assert body["emergency_cover_months"] is None


async def test_the_watch_rate_leaves_this_month_and_months_without_income_out(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-DSH-007"""
    account = await create_account(api_client, name="Konto")
    food = await create_category(api_client, name="Jedzenie")
    salary = await create_category(api_client, name="Pensja", type="income")
    first_of_month = datetime.date.today().replace(day=1)
    last_month = first_of_month - datetime.timedelta(days=1)
    rows = [
        (last_month, salary, "income", "4000.00"),
        (last_month, food, "expense", "3000.00"),
        # This month: spent, nothing earned yet. Not in the mean.
        (first_of_month, food, "expense", "900.00"),
    ]
    for date, category, kind, amount in rows:
        response = await api_client.post(
            "/api/v1/transactions/",
            json={
                "account_id": account["id"],
                "category_id": category["id"],
                "amount": amount,
                "type": kind,
                "date": date.isoformat(),
                "description": "Wpis",
            },
        )
        assert response.status_code == 201, response.text

    body = (await api_client.get(WATCH)).json()

    assert body["savings_rate_pct"] == "25.0"


async def test_a_currency_that_is_not_three_letters_is_refused(api_client: AsyncClient) -> None:
    assert (await api_client.get(WATCH, params={"currency": "zloty"})).status_code == 422
