# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/reports/builder`` and ``/api/v1/reports/saved``: the report builder's API.

Covers: KAL-RPT-002, KAL-RPT-004, KAL-RPT-005, KAL-RPT-007, KAL-RPT-009, KAL-RPT-010,
KAL-RPT-011, KAL-RPT-017, KAL-RPT-018, KAL-RPT-019

Amounts are the literals of the scenarios; names are made up.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.report import SavedReport
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, transaction_payload

RUN = "/api/v1/reports/builder/run"
OPTIONS = "/api/v1/reports/builder/options"
SAVED = "/api/v1/reports/saved"


async def _spend(
    client: AsyncClient, account: int, category: int | None, amount: str, date: str, **extra: Any
) -> None:
    body = transaction_payload(account, category or 0, amount=amount, date=date, **extra)
    if category is None:
        # Uncategorised money in the reports is a split line without a category.
        body.update(category_id=None, is_split=True, splits=[{"amount": amount}])
    created = await client.post("/api/v1/transactions/", json=body)
    assert created.status_code == 201, created.text


async def _ledger(client: AsyncClient) -> tuple[int, int, int]:
    """An account with 9 000 + 7 000 on Czynsz, 1 000 on Jedzenie, 500 uncategorised (2025)."""
    account = (await create_account(client, name="Konto raportu"))["id"]
    rent = (await create_category(client, name="Czynsz raportu"))["id"]
    food = (await create_category(client, name="Jedzenie raportu"))["id"]
    await _spend(client, account, rent, "9000.00", "2025-01-13")
    await _spend(client, account, rent, "7000.00", "2025-02-10")
    await _spend(client, account, food, "1000.00", "2025-04-08")
    await _spend(client, account, None, "500.00", "2025-04-09")
    return account, rent, food


def _query(account: int, **overrides: Any) -> dict[str, Any]:
    return {
        "date_preset": "custom",
        "date_from": "2025-01-01",
        "date_to": "2025-12-31",
        "account_ids": [account],
        **overrides,
    }


async def _run(client: AsyncClient, body: dict[str, Any]) -> dict[str, Any]:
    response = await client.post(RUN, json=body)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def _refusal(response: Any) -> tuple[int, str | None, str | None]:
    error = response.json()["error"]
    return response.status_code, error.get("field"), error.get("message_key")


async def test_ranked_rows_with_shares_and_a_total(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-002, KAL-RPT-019"""
    account, _rent, _food = await _ledger(api_client)
    answer = await _run(api_client, _query(account))
    result = answer["result"]
    assert result["shape"] == "rows"
    assert [(r["label"], r["value"]) for r in result["rows"]] == [
        ({"kind": "category", "value": "Czynsz raportu"}, "16000.00"),
        ({"kind": "category", "value": "Jedzenie raportu"}, "1000.00"),
        ({"kind": "uncategorised", "value": ""}, "500.00"),
    ]
    assert [round(r["share"], 2) for r in result["rows"]] == [91.43, 5.71, 2.86]
    assert result["total"] == "17500.00"
    assert answer["config"]["dimension"] == "category"
    assert answer["options"]["has_total"] is True


async def test_a_run_says_which_days_it_covered(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-021

    The days come from the server, so the page names a period without a
    calendar of its own.
    """
    account, _rent, _food = await _ledger(api_client)
    custom = await _run(api_client, _query(account))
    assert (custom["date_from"], custom["date_to"]) == ("2025-01-01", "2025-12-31")
    every = await _run(api_client, _query(account, date_preset="all_time"))
    assert (every["date_from"], every["date_to"]) == (None, None)
    year = await _run(api_client, _query(account, date_preset="this_year"))
    today = datetime.date.today()
    assert year["date_from"] == f"{today.year}-01-01"
    assert year["date_to"] == today.isoformat()


async def test_a_run_counts_the_transactions_in_its_scope(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-003

    Four transactions in 2025 on one account; the eyebrow counts those the
    query took in, a category filter counting a transaction once.
    """
    account, rent, _food = await _ledger(api_client)
    assert (await _run(api_client, _query(account)))["transactions"] == 4
    april = _query(account, date_from="2025-04-01")
    assert (await _run(api_client, april))["transactions"] == 2
    rent_only = _query(account, category_ids=[rent])
    assert (await _run(api_client, rent_only))["transactions"] == 2
    incomes = _query(account, transaction_types=["income"])
    assert (await _run(api_client, incomes))["transactions"] == 0


async def test_the_average_has_no_total(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-004"""
    account, _rent, _food = await _ledger(api_client)
    answer = await _run(api_client, _query(account, metric="avg"))
    assert answer["result"]["total"] is None
    assert answer["result"]["rows"][0]["value"] == "8000.00"
    assert answer["options"]["has_total"] is False
    pivot = await _run(
        api_client, _query(account, metric="avg", series="month", chart_type="table")
    )
    assert pivot["result"]["series_totals"] is None
    assert pivot["result"]["grand_total"] is None
    assert {row["total"] for row in pivot["result"]["rows"]} == {None}


async def test_a_pivot_with_change_along_each_row(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-005, KAL-RPT-009"""
    account, _rent, _food = await _ledger(api_client)
    answer = await _run(
        api_client, _query(account, series="month", chart_type="table", columns=["change"])
    )
    result = answer["result"]
    assert result["shape"] == "pivot"
    assert [s["value"] for s in result["series"]] == ["2025-01", "2025-02", "2025-03", "2025-04"]
    assert {s["kind"] for s in result["series"]} == {"text"}
    rent = result["rows"][0]
    assert rent["label"] == {"kind": "category", "value": "Czynsz raportu"}
    assert [c["value"] for c in rent["cells"]] == ["9000.00", "7000.00", "0.00", "0.00"]
    assert [c["change"] for c in rent["cells"]] == [None, "-2000.00", "-7000.00", "0.00"]
    assert [None if c["change_pct"] is None else round(c["change_pct"]) for c in rent["cells"]] == [
        None,
        -22,
        -100,
        None,
    ]
    assert rent["total"] == "16000.00"
    assert result["series_totals"] == ["9000.00", "7000.00", "0.00", "1500.00"]
    assert result["grand_total"] == "17500.00"
    assert answer["options"]["active_columns"] == ["change"]


async def test_weekday_and_type_labels_carry_a_kind(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-019"""
    account, _rent, _food = await _ledger(api_client)
    weekdays = await _run(api_client, _query(account, dimension="weekday"))
    # 2025-01-13, 2025-02-10 are Mondays; 2025-04-08 a Tuesday, 2025-04-09 a Wednesday.
    assert [r["label"] for r in weekdays["result"]["rows"]] == [
        {"kind": "weekday", "value": "1"},
        {"kind": "weekday", "value": "2"},
        {"kind": "weekday", "value": "3"},
    ]
    types = await _run(api_client, _query(account, dimension="type"))
    assert [r["label"] for r in types["result"]["rows"]] == [{"kind": "type", "value": "expense"}]


async def test_the_query_says_what_it_allows(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-010, KAL-RPT-011"""
    by_category = (await api_client.post(OPTIONS, json={})).json()
    assert by_category["config"]["dimension"] == "category"
    assert by_category["config"]["top_n"] == 10
    columns = {
        c["column"]: (c["available"], c["reason_key"]) for c in by_category["options"]["columns"]
    }
    assert columns == {
        "share": (True, None),
        "rank": (True, None),
        "change": (False, "reports.column_needs_time_axis"),
        "moving_avg": (False, "reports.column_needs_time_axis"),
    }

    trend = (
        await api_client.post(OPTIONS, json={"dimension": "month", "columns": ["moving_avg"]})
    ).json()
    assert trend["options"]["active_columns"] == ["moving_avg"]
    assert trend["options"]["top_n_applies"] is False
    plain = (await api_client.post(OPTIONS, json={"dimension": "month"})).json()
    assert plain["options"]["top_n_applies"] is True

    pivot = (await api_client.post(OPTIONS, json={"series": "weekday"})).json()
    charts = {
        c["chart_type"]: (c["available"], c["reason_key"]) for c in pivot["options"]["charts"]
    }
    assert charts == {
        "bar": (True, None),
        "line": (True, None),
        "pie": (False, "reports.chart_unavailable_with_series"),
        "donut": (False, "reports.chart_unavailable_with_series"),
        "table": (True, None),
    }
    by_account = (await api_client.post(OPTIONS, json={"series": "account"})).json()
    assert ("line", False, "reports.chart_needs_time_series") in {
        (c["chart_type"], c["available"], c["reason_key"]) for c in by_account["options"]["charts"]
    }


async def test_a_chart_that_cannot_draw_falls_back_to_bars(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-019"""
    account, _rent, _food = await _ledger(api_client)
    answer = await _run(api_client, _query(account, series="month", chart_type="pie"))
    assert answer["config"]["chart_type"] == "bar"
    draft = (
        await api_client.post(OPTIONS, json={"series": "account", "chart_type": "line"})
    ).json()
    assert draft["config"]["chart_type"] == "bar"


async def test_the_grouping_takes_the_second_dimension_while_editing(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-RPT-017"""
    draft = await api_client.post(OPTIONS, json={"dimension": "month", "series": "month"})
    assert draft.status_code == 200
    assert (draft.json()["config"]["dimension"], draft.json()["config"]["series"]) == (
        "month",
        None,
    )


REFUSED: list[tuple[dict[str, Any], str, str | None]] = [
    ({"transaction_types": []}, "transaction_types", "reports.err_types_required"),
    ({"dimension": "month", "series": "month"}, "series", "reports.err_series_same"),
    ({"series": "category"}, "series", "reports.err_series_same"),
    ({"top_n": 101}, "top_n", "reports.err_top_n_range"),
    ({"top_n": -1}, "top_n", "reports.err_top_n_range"),
    ({"date_preset": "custom", "date_from": "2025-02-30"}, "date_from", "errors.field.date"),
    ({"account_ids": list(range(1, 1002))}, "account_ids", None),
    ({"category_ids": [0]}, "category_ids.0", "errors.field.at_least"),
    ({"window": 5}, "window", None),
    ({"columns": ["share"] * 5}, "columns", None),
    ({"dimension": "payee"}, "dimension", None),
]


@pytest.mark.parametrize(("body", "field", "key"), REFUSED)
async def test_a_query_is_refused_at_its_field(
    api_client: AsyncClient, body: dict[str, Any], field: str, key: str | None
) -> None:
    """Covers: KAL-RPT-017"""
    assert _refusal(await api_client.post(RUN, json=body)) == (422, field, key)
    saved = await api_client.post(SAVED, json={"name": "Raport", "config": body})
    assert _refusal(saved) == (422, f"config.{field}", key)
    assert (await api_client.get(SAVED)).json() == []


async def test_a_saved_report_needs_a_name(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-017"""
    for name, key in (("   ", "reports.name_required"), ("R" * 101, "errors.field.too_long")):
        refused = await api_client.post(SAVED, json={"name": name})
        assert _refusal(refused) == (422, "name", key)
    assert (await api_client.get(SAVED)).json() == []


async def test_save_open_list_and_delete_a_report(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-018"""
    body = {
        "name": "  Wydatki według konta  ",
        "config": {"dimension": "account", "metric": "count", "top_n": 0},
    }
    created = await api_client.post(SAVED, json=body)
    assert created.status_code == 201, created.text
    report = created.json()
    assert report["name"] == "Wydatki według konta"
    assert (report["config"]["dimension"], report["config"]["metric"]) == ("account", "count")
    assert report["config"]["top_n"] == 0
    other = (await api_client.post(SAVED, json={"name": "Autobus"})).json()
    assert [r["name"] for r in (await api_client.get(SAVED)).json()] == [
        "Autobus",
        "Wydatki według konta",
    ]
    opened = await api_client.get(f"{SAVED}/{report['id']}")
    assert opened.json() == report

    assert (await api_client.delete(f"{SAVED}/{report['id']}")).status_code == 204
    # Another tab deleted it first: the second delete is told so.
    again = await api_client.delete(f"{SAVED}/{report['id']}")
    assert _refusal(again) == (404, None, "reports.err_not_found")
    assert _refusal(await api_client.get(f"{SAVED}/{report['id']}"))[0] == 404
    assert [r["id"] for r in (await api_client.get(SAVED)).json()] == [other["id"]]
    assert (await api_client.get(f"{SAVED}/{2**31}")).status_code == 422


async def test_a_report_saved_by_an_older_version_still_opens(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-RPT-007"""
    old = {
        "dimension": "weekday",
        "metric": "sum",
        "chart_type": "pie",
        "transaction_types": [],
        "date_preset": "custom",
        "date_from": "2025-01-01",
        "date_to": "not a date",
        "account_ids": [],
        "category_ids": [],
        "top_n": None,
    }
    broken = {"dimension": "account", "series": "account", "top_n": 500, "chart_type": "line"}
    unknown_types = {"transaction_types": ["loan", "x"]}
    for name, config in (
        ("Stary raport", json.dumps(old)),
        ("Zepsuty raport", json.dumps(broken)),
        ("Nieznane typy", json.dumps(unknown_types)),
    ):
        session.add(SavedReport(name=name, config=config))
    session.add(SavedReport(name="Nie JSON", config="{"))
    await session.commit()

    listed = {r["name"]: r["config"] for r in (await api_client.get(SAVED)).json()}
    assert listed["Stary raport"] == {
        "dimension": "weekday",
        "series": None,
        "metric": "sum",
        "chart_type": "pie",
        "transaction_types": ["expense", "income", "transfer"],
        "date_preset": "custom",
        "date_from": "2025-01-01",
        "date_to": None,
        "account_ids": [],
        "category_ids": [],
        "top_n": 0,
        "columns": [],
        "window": 3,
    }
    assert (listed["Zepsuty raport"]["series"], listed["Zepsuty raport"]["top_n"]) == (None, 100)
    assert listed["Zepsuty raport"]["chart_type"] == "line"
    assert listed["Nie JSON"]["dimension"] == "category"
    assert listed["Nieznane typy"]["transaction_types"] == ["expense", "income", "transfer"]
    # What it reads as, it runs as: the ranked rows it always was.
    answer = await _run(api_client, listed["Stary raport"])
    assert answer["result"]["shape"] == "rows"


async def test_the_reports_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-RPT-018"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    created = await http.post(SAVED, json={"name": "Ich raport"}, headers=theirs)
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]

    assert (await http.get(f"{SAVED}/{report_id}", headers=ours)).status_code == 404
    assert (await http.delete(f"{SAVED}/{report_id}", headers=ours)).status_code == 404
    assert (await http.get(SAVED, headers=ours)).json() == []
    assert [r["id"] for r in (await http.get(SAVED, headers=theirs)).json()] == [report_id]


ROUTES = [
    ("POST", RUN),
    ("POST", OPTIONS),
    ("GET", SAVED),
    ("POST", SAVED),
    ("GET", f"{SAVED}/1"),
    ("DELETE", f"{SAVED}/1"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-RPT-018"""
    response = await api_client_unauth.request(method, path, json={})
    assert response.status_code == 401
