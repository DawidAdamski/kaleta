# SPDX-License-Identifier: AGPL-3.0-or-later
"""Money flow, spending by category and top merchants over the period a page picks.

Covers: KAL-FLW-001, KAL-FLW-002, KAL-RPT-016, KAL-RPT-101, KAL-RPT-102, KAL-PID-003, KAL-API-016

A page asks for a month (``year``, ``month``), a year (``year``) or a range with
both days included (``start``, ``last``); the server works out the days. Amounts
are the literals of the scenarios.
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.integration.conftest import create_account, create_category

R = "/api/v1/reports"


async def _book(
    client: AsyncClient,
    account_id: int,
    category_id: int,
    amount: str,
    kind: str,
    day: str,
    payee_id: int | None = None,
) -> int:
    body = {
        "account_id": account_id,
        "category_id": category_id,
        "amount": amount,
        "type": kind,
        "date": day,
    }
    if payee_id is not None:
        body["payee_id"] = payee_id
    resp = await client.post("/api/v1/transactions/", json=body)
    assert resp.status_code == 201, resp.text
    return int(resp.json()["id"])


async def _july_and_august(client: AsyncClient) -> None:
    """July 2025 ends with money left and 400.00 lent; August is covered from savings."""
    account = await create_account(client, name="mKonto", balance="0.00")
    salary = (await create_category(client, name="Pensja", type="income"))["id"]
    rent = (await create_category(client, name="Czynsz", type="expense"))["id"]
    lent = (await create_category(client, name="Pożyczka", type="expense"))["id"]
    await _book(client, account["id"], salary, "6000.00", "income", "2025-07-10")
    await _book(client, account["id"], rent, "2500.00", "expense", "2025-07-31")
    await _book(client, account["id"], salary, "1000.00", "income", "2025-08-10")
    await _book(client, account["id"], rent, "1500.00", "expense", "2025-08-10")
    loan_tx = await _book(client, account["id"], lent, "400.00", "expense", "2025-07-12")
    loan = await client.post(
        "/api/v1/personal-loans/",
        json={
            "counterparty_name": "Ola",
            "direction": "outgoing",
            "principal": "400.00",
            "opened_at": "2025-07-12",
            "transaction_id": loan_tx,
        },
    )
    assert loan.status_code == 201, loan.text


def _links(body: dict[str, list[dict[str, str]]]) -> set[tuple[str, str, str]]:
    """Each ribbon by the labels of its ends, as the chart names them."""
    labels = {node["id"]: node["label"] for node in body["nodes"]}
    return {
        (labels[link["source"]], labels[link["target"]], link["amount"]) for link in body["links"]
    }


async def test_the_money_flow_of_a_month_shows_the_loan_beside_the_net(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-FLW-001, KAL-FLW-002, KAL-RPT-102"""
    await _july_and_august(api_client)

    month = await api_client.get(f"{R}/money-flow", params={"year": 2025, "month": 7})
    days = await api_client.get(
        f"{R}/money-flow", params={"start": "2025-07-01", "last": "2025-07-31"}
    )

    assert month.status_code == 200, month.text
    body = month.json()
    assert (body["total_in"], body["total_out"], body["net"]) == ("6000.00", "2500.00", "3500.00")
    assert (body["outcome"], body["outcome_amount"]) == ("surplus", "3500.00")
    assert body["loans"] == [{"direction": "out", "amount": "400.00"}]
    assert body["period_label"] == "2025-07"
    assert _links(body) == {
        ("Pensja", "Budget", "6000.00"),
        ("Budget", "Czynsz", "2500.00"),
        ("Budget", "Loans", "400.00"),
        ("Budget", "Surplus", "3100.00"),
    }
    # The same days asked for as a range, the 31st included.
    assert days.json() == body

    august = (await api_client.get(f"{R}/money-flow", params={"year": 2025, "month": 8})).json()
    assert (august["net"], august["outcome"], august["outcome_amount"]) == (
        "-500.00",
        "deficit",
        "500.00",
    )
    assert ("Covered from savings", "Budget", "500.00") in _links(august)
    assert august["loans"] == []


async def test_the_money_flow_of_a_year(api_client: AsyncClient) -> None:
    """Covers: KAL-FLW-001"""
    await _july_and_august(api_client)

    resp = await api_client.get(f"{R}/money-flow", params={"year": 2025})

    body = resp.json()
    assert (body["period_label"], body["total_in"], body["total_out"]) == (
        "2025",
        "7000.00",
        "4000.00",
    )


async def test_a_period_that_is_not_one_is_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-API-016"""
    asked = [
        ({}, "start"),
        ({"month": 7}, "start"),
        ({"last": "2025-07-31"}, "start"),
        ({"year": 2025, "start": "2025-07-01", "last": "2025-07-31"}, "start"),
        ({"start": "2025-07-01"}, "end"),
        ({"start": "2025-07-01", "end": "2025-08-01", "last": "2025-07-31"}, "end"),
        ({"start": "2025-07-01", "last": "9999-12-31"}, "end"),
    ]
    for params, field in asked:
        resp = await api_client.get(f"{R}/money-flow", params=params)
        assert resp.status_code == 422, params
        error = resp.json()["error"]
        assert (error["message_key"], error["field"]) == ("errors.report.period_unclear", field)


async def test_a_reversed_or_too_long_range_is_refused_at_its_last_day(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-API-016, KAL-RPT-016 — money flow too, which took any range before."""
    for path in ("money-flow", "spending-by-category", "top-merchants"):
        one_day = await api_client.get(
            f"{R}/{path}", params={"start": "2025-03-01", "last": "2025-03-01"}
        )
        reversed_ = await api_client.get(
            f"{R}/{path}", params={"start": "2025-03-10", "last": "2025-03-08"}
        )
        too_long = await api_client.get(
            f"{R}/{path}", params={"start": "2025-01-01", "last": "2026-01-02"}
        )
        assert [one_day.status_code, reversed_.status_code, too_long.status_code] == [
            200,
            422,
            422,
        ], path
        assert reversed_.json()["error"]["message_key"] == "errors.report.range_reversed"
        assert too_long.json()["error"]["message_key"] == "errors.report.range_too_long"
        assert {reversed_.json()["error"]["field"], too_long.json()["error"]["field"]} == {"end"}


async def test_spending_by_category_includes_the_last_day(api_client: AsyncClient) -> None:
    """Covers: KAL-RPT-101"""
    account = await create_account(api_client, name="mKonto", balance="0.00")
    rent = (await create_category(api_client, name="Czynsz", type="expense"))["id"]
    film = (await create_category(api_client, name="Kino", type="expense"))["id"]
    books = (await create_category(api_client, name="Książki", type="expense"))["id"]
    await _book(api_client, account["id"], rent, "300.00", "expense", "2025-10-31")
    await _book(api_client, account["id"], film, "100.00", "expense", "2025-10-05")
    await _book(api_client, account["id"], books, "50.00", "expense", "2025-11-01")

    by_last = await api_client.get(
        f"{R}/spending-by-category", params={"start": "2025-10-01", "last": "2025-10-31"}
    )
    by_end = await api_client.get(
        f"{R}/spending-by-category", params={"start": "2025-10-01", "end": "2025-11-01"}
    )

    body = by_last.json()
    assert [(row["category"], row["amount"], row["share_pct"]) for row in body["rows"]] == [
        ("Czynsz", "300.00", "75.00"),
        ("Kino", "100.00", "25.00"),
    ]
    assert (body["start"], body["last"], body["end"], body["total"]) == (
        "2025-10-01",
        "2025-10-31",
        "2025-11-01",
        "400.00",
    )
    assert by_end.json() == body


async def test_top_merchants_include_the_last_day(api_client: AsyncClient) -> None:
    """Covers: KAL-PID-003"""
    account = await create_account(api_client, name="mKonto", balance="0.00")
    food = (await create_category(api_client, name="Zakupy", type="expense"))["id"]
    shop = await api_client.post("/api/v1/payees/", json={"name": "Sklep Ola"})
    assert shop.status_code == 201, shop.text
    await _book(
        api_client, account["id"], food, "80.00", "expense", "2025-10-31", shop.json()["id"]
    )

    resp = await api_client.get(
        f"{R}/top-merchants", params={"start": "2025-10-01", "last": "2025-10-31"}
    )

    assert resp.json() == [{"name": "Sklep Ola", "amount": "80.00", "count": 1}]


async def test_the_range_reports_need_a_signed_in_member(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-API-016"""
    for path in ("money-flow?year=2025", "spending-by-category", "top-merchants"):
        resp = await api_client_unauth.get(f"{R}/{path}")
        assert (resp.status_code, resp.json()["error"]["code"]) == (401, "unauthorized")
