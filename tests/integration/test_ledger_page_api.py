# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/ledger`` gives the transactions screen, and how it refuses.

Covers: KAL-PAG-006, KAL-PAG-007, KAL-PAG-008, KAL-PAG-009, KAL-PAG-010, KAL-PAG-011,
KAL-PAG-012, KAL-TXN-034

Amounts, names and counts are the literals of the KAL-PAG scenarios.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from kaleta.models.transaction import Transaction
from kaleta.models.user import User
from kaleta.services import transaction_service
from tests.conftest import SUITE_FAMILY
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category

LEDGER = "/api/v1/ledger"
TRANSACTIONS = "/api/v1/transactions"


def _error(response: Response) -> tuple[int, str | None]:
    return response.status_code, response.json()["error"].get("message_key")


async def _page(client: AsyncClient, **params: Any) -> dict[str, Any]:
    response = await client.get(LEDGER, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def _post(client: AsyncClient, body: dict[str, Any]) -> dict[str, Any]:
    response = await client.post(f"{TRANSACTIONS}/", json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


async def _expenses(
    client: AsyncClient, count: int, start: datetime.date, account: str = "PKO Konto"
) -> tuple[int, int]:
    """``count`` expenses of 50.00, one a day from ``start`` on; the account and category."""
    account_row = await create_account(client, name=account)
    food = await create_category(client, name=f"Jedzenie {account}")
    rows = [
        {
            "account_id": account_row["id"],
            "category_id": food["id"],
            "amount": "50.00",
            "type": "expense",
            "date": (start + datetime.timedelta(days=i)).isoformat(),
            "description": f"Zakupy {i + 1}",
        }
        for i in range(count)
    ]
    response = await client.post(f"{TRANSACTIONS}/bulk", json={"transactions": rows})
    assert response.status_code == 201, response.text
    return account_row["id"], food["id"]


def _nets(group: dict[str, Any]) -> list[str]:
    """A PLN band's nets, as figures."""
    return [entry["net"] for entry in group["nets"] if entry["currency"] == "PLN"]


async def _week_of_money(client: AsyncClient) -> dict[str, int]:
    """KAL-PAG-005's week: income 9240.00, expense 128.74, and a transfer between two accounts."""
    main = await create_account(client, name="PKO Konto")
    savings = await create_account(client, name="Oszczędności")
    salary = await create_category(client, name="Pensja", type="income")
    food = await create_category(client, name="Jedzenie")
    income = await _post(
        client,
        {
            "account_id": main["id"],
            "category_id": salary["id"],
            "amount": "9240.00",
            "type": "income",
            "date": "2026-06-29",
            "description": "Wypłata",
        },
    )
    expense = await _post(
        client,
        {
            "account_id": main["id"],
            "category_id": food["id"],
            "amount": "128.74",
            "type": "expense",
            "date": "2026-07-02",
            "description": "Biedronka",
        },
    )
    transfer = await client.post(
        f"{TRANSACTIONS}/transfers",
        json={
            "from_account_id": main["id"],
            "to_account_id": savings["id"],
            "amount": "1000.00",
            "date": "2026-07-01",
            "description": "Na oszczędności",
        },
    )
    assert transfer.status_code == 201, transfer.text
    return {
        "income": income["id"],
        "expense": expense["id"],
        "out": transfer.json()["outgoing"]["id"],
        "in": transfer.json()["incoming"]["id"],
    }


# ── The page ─────────────────────────────────────────────────────────────────


async def test_a_page_is_cut_and_clamped_by_the_server(api_client: AsyncClient) -> None:
    """Covers: KAL-PAG-006"""
    await _expenses(api_client, 60, datetime.date(2026, 1, 1))

    first = await _page(api_client, page_size=25)
    assert (first["total"], first["page"], first["pages"], len(first["rows"])) == (60, 1, 3, 25)
    # Newest first, signed: an expense is money out.
    assert first["rows"][0]["description"] == "Zakupy 60"
    assert first["rows"][0]["amount"] == "-50.00"
    assert first["rows"][0]["counts_in_net"] is True

    second = await _page(api_client, page_size=25, page=2)
    assert [r["description"] for r in second["rows"]][:2] == ["Zakupy 35", "Zakupy 34"]

    past_the_end = await _page(api_client, page_size=25, page=9)
    assert (past_the_end["page"], len(past_the_end["rows"])) == (3, 10)

    for size in (24, 501):
        response = await api_client.get(LEDGER, params={"page_size": size})
        assert response.status_code == 422


async def test_a_row_carries_what_the_ledger_shows(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PAG-007"""
    account = await create_account(api_client, name="PKO Konto", currency="PLN")
    food = await create_category(api_client, name="Jedzenie")
    groceries = await create_category(api_client, name="Zakupy", parent_id=food["id"])
    cafe = await create_category(api_client, name="Kawiarnia", parent_id=food["id"])
    tag_ids = []
    for name in ("online", "Subscription", "Card"):
        response = await api_client.post("/api/v1/tags/", json={"name": name})
        tag_ids.append(response.json()["id"])
    plain = await _post(
        api_client,
        {
            "account_id": account["id"],
            "category_id": groceries["id"],
            "amount": "84.20",
            "type": "expense",
            "date": "2026-03-02",
            "description": "Lidl Poznań",
            "notes": "Na weekend",
            "payee_name": "Lidl",
            "tag_ids": tag_ids,
        },
    )
    await _post(
        api_client,
        {
            "account_id": account["id"],
            "amount": "100.00",
            "type": "expense",
            "date": "2026-03-01",
            "description": "Galeria",
            "is_split": True,
            "splits": [
                {"category_id": groceries["id"], "amount": "60.00"},
                {"category_id": cafe["id"], "amount": "40.00"},
            ],
        },
    )

    rows = (await _page(api_client))["rows"]

    first, split = rows
    assert first["id"] == plain["id"]
    assert first["category"]["label"] == "Jedzenie → Zakupy"
    assert (first["payee_name"], first["currency"], first["account_name"]) == (
        "Lidl",
        "PLN",
        "PKO Konto",
    )
    assert (first["has_notes"], first["notes"]) == (True, "Na weekend")
    assert [t["name"] for t in first["tags"]] == ["Card", "online", "Subscription"]
    assert first["user_id"] == SUITE_FAMILY.member_user_id
    assert first["planned"] is None
    assert split["category"] is None
    assert [(line["amount"], line["category"]["label"]) for line in split["splits"]] == [
        ("60.00", "Jedzenie → Zakupy"),
        ("40.00", "Jedzenie → Kawiarnia"),
    ]

    # The transaction itself says the same, so an edit can resend its tags.
    one = (await api_client.get(f"{TRANSACTIONS}/{plain['id']}")).json()
    assert sorted(t["name"] for t in one["tags"]) == ["Card", "Subscription", "online"]
    assert one["user_id"] == SUITE_FAMILY.member_user_id

    # "Added by" and tag filters, on the ledger and on the plain list.
    partner = User(username="partner@example.test", email="partner@example.test")
    session.add(partner)
    await session.flush()
    await session.execute(
        update(Transaction).where(Transaction.id == plain["id"]).values(user_id=partner.id)
    )
    await session.commit()
    by_partner = await _page(api_client, user_ids=[partner.id])
    assert [r["id"] for r in by_partner["rows"]] == [plain["id"]]
    listed = (await api_client.get(f"{TRANSACTIONS}/", params={"tag_ids": [tag_ids[0]]})).json()
    assert [r["id"] for r in listed["items"]] == [plain["id"]]
    assert listed["total"] == 1
    listed = (await api_client.get(f"{TRANSACTIONS}/", params={"user_ids": [partner.id]})).json()
    assert [r["id"] for r in listed["items"]] == [plain["id"]]


# ── Bands ────────────────────────────────────────────────────────────────────


async def test_a_band_carries_the_net_of_its_rows(api_client: AsyncClient) -> None:
    """Covers: KAL-PAG-008"""
    await _week_of_money(api_client)

    week = await _page(api_client, grouping="week")
    [band] = week["groups"]
    assert (band["key"], band["start"], band["end"], band["index"]) == (
        "2026-06-29",
        "2026-06-29",
        "2026-07-05",
        27,
    )
    assert (band["first_row"], band["row_count"]) == (0, 4)
    assert band["nets"] == [{"currency": "PLN", "net": "9111.26"}]
    transfers = [r for r in week["rows"] if r["type"] == "transfer"]
    assert [r["counts_in_net"] for r in transfers] == [False, False]

    month = await _page(api_client, grouping="month")
    assert [(g["key"], g["start"], g["end"], _nets(g)) for g in month["groups"]] == [
        ("2026-07", "2026-07-01", "2026-07-31", ["-128.74"]),
        ("2026-06", "2026-06-01", "2026-06-30", ["9240.00"]),
    ]

    # Weeks from the 1st of the month cut the same days differently.
    by_month_day = await _page(api_client, grouping="week", week_start="month_day_1")
    assert [(g["start"], g["end"], _nets(g)) for g in by_month_day["groups"]] == [
        ("2026-07-01", "2026-07-07", ["-128.74"]),
        ("2026-06-29", "2026-06-30", ["9240.00"]),
    ]
    assert (await _page(api_client))["groups"] == []


async def test_upcoming_planned_rows_head_the_first_page_only(api_client: AsyncClient) -> None:
    """Covers: KAL-PAG-009"""
    today = datetime.date.today()
    account_id, _food = await _expenses(api_client, 30, today - datetime.timedelta(days=40))
    plan = await api_client.post(
        "/api/v1/planned-transactions/",
        json={
            "name": "Czynsz",
            "amount": "2500.00",
            "type": "expense",
            "account_id": account_id,
            "frequency": "monthly",
            "start_date": (today + datetime.timedelta(days=2)).isoformat(),
        },
    )
    assert plan.status_code == 201, plan.text
    plan_id = plan.json()["id"]
    due = (today + datetime.timedelta(days=2)).isoformat()

    first = await _page(api_client, page_size=25, upcoming_days=7, grouping="week")
    head = first["rows"][0]
    assert head["id"] is None
    assert head["planned"] == {
        "key": f"planned:{plan_id}:{due}",
        "plan_id": plan_id,
        "plan_name": "Czynsz",
        "days_ahead": 2,
    }
    assert (head["amount"], head["counts_in_net"], head["user_id"]) == ("-2500.00", False, None)
    assert (first["total"], first["upcoming_count"], len(first["rows"])) == (30, 1, 26)
    # The promise has a week of its own (the last expense is 11 days old), and a
    # band of promises alone has no net: no money has moved in it.
    assert (first["groups"][0]["row_count"], first["groups"][0]["nets"]) == (1, [])

    second = await _page(api_client, page_size=25, page=2, upcoming_days=7)
    assert all(row["planned"] is None for row in second["rows"])
    tag = (await api_client.post("/api/v1/tags/", json={"name": "Dom"})).json()
    tagged = await _page(api_client, upcoming_days=7, tag_ids=[tag["id"]])
    assert (tagged["upcoming_count"], tagged["rows"]) == (0, [])
    assert (await _page(api_client, upcoming_days=0))["upcoming_count"] == 0


# ── The selection total ──────────────────────────────────────────────────────


async def test_the_server_totals_a_selection(api_client: AsyncClient) -> None:
    """Covers: KAL-PAG-010"""
    ids = await _week_of_money(api_client)

    response = await api_client.post(
        f"{LEDGER}/net", json={"ids": [ids["income"], ids["expense"], ids["out"]]}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"count": 3, "nets": [{"currency": "PLN", "net": "9111.26"}]}

    gone = await api_client.post(f"{LEDGER}/net", json={"ids": [ids["income"], 2_000_000]})
    assert _error(gone) == (404, "errors.transaction.not_found_id")
    for ids_sent in ([], list(range(1, 1002)), [0], [2**31]):
        response = await api_client.post(f"{LEDGER}/net", json={"ids": ids_sent})
        assert response.status_code == 422, ids_sent


async def test_nets_are_kept_apart_by_currency(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-034"""
    pln = await create_account(api_client, name="PKO Konto", currency="PLN")
    eur = await create_account(api_client, name="Revolut EUR", currency="EUR")
    food = await create_category(api_client, name="Jedzenie")
    rows = [
        (pln["id"], "128.74", "2026-07-02", "Biedronka"),
        (eur["id"], "20.00", "2026-07-03", "Bäckerei"),
        (eur["id"], "4.50", "2026-07-04", "Kawa"),
    ]
    ids = [
        (
            await _post(
                api_client,
                {
                    "account_id": account_id,
                    "category_id": food["id"],
                    "amount": amount,
                    "type": "expense",
                    "date": day,
                    "description": text,
                },
            )
        )["id"]
        for account_id, amount, day, text in rows
    ]

    [band] = (await _page(api_client, grouping="week"))["groups"]
    assert band["nets"] == [
        {"currency": "EUR", "net": "-24.50"},
        {"currency": "PLN", "net": "-128.74"},
    ]

    response = await api_client.post(f"{LEDGER}/net", json={"ids": ids})
    assert response.status_code == 200, response.text
    assert response.json() == {
        "count": 3,
        "nets": [{"currency": "EUR", "net": "-24.50"}, {"currency": "PLN", "net": "-128.74"}],
    }
    # Only transfers: nothing counts, so there is no net at all.
    savings = await create_account(api_client, name="Oszczędności", currency="PLN")
    transfer = await api_client.post(
        f"{TRANSACTIONS}/transfers",
        json={
            "from_account_id": pln["id"],
            "to_account_id": savings["id"],
            "amount": "100.00",
            "date": "2026-07-05",
            "description": "Na oszczędności",
        },
    )
    assert transfer.status_code == 201, transfer.text
    legs = [transfer.json()["outgoing"]["id"], transfer.json()["incoming"]["id"]]
    only_transfers = await api_client.post(f"{LEDGER}/net", json={"ids": legs})
    assert only_transfers.json() == {"count": 2, "nets": []}


# ── Search ───────────────────────────────────────────────────────────────────


async def test_a_search_says_when_it_stopped_reading(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-PAG-011"""
    await _expenses(api_client, 5, datetime.date(2026, 2, 1))

    whole = await _page(api_client, search="zakupy")
    assert (whole["total"], whole["search_truncated"]) == (5, False)

    monkeypatch.setattr(transaction_service, "SEARCH_SCAN_LIMIT", 3)
    cut = await _page(api_client, search="ZAKUPY")
    assert (cut["total"], cut["search_truncated"]) == (3, True)
    assert [r["description"] for r in cut["rows"]] == ["Zakupy 5", "Zakupy 4", "Zakupy 3"]
    assert (await _page(api_client))["search_truncated"] is False
    too_long = await api_client.get(LEDGER, params={"search": "x" * 201})
    assert too_long.status_code == 422


# ── Members ──────────────────────────────────────────────────────────────────


async def test_the_members_say_who_added_a_row(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PAG-012"""
    alone = (await api_client.get(f"{LEDGER}/members")).json()
    assert alone["is_household"] is False
    assert [m["id"] for m in alone["members"]] == [SUITE_FAMILY.member_user_id]

    session.add(User(username="ewa@example.test", email="ewa@example.test", display_name="Ewa"))
    session.add(User(username="jan@example.test", email="jan@example.test"))
    await session.commit()

    both = (await api_client.get(f"{LEDGER}/members")).json()
    assert both["is_household"] is True
    assert [m["name"] for m in both["members"]][1:] == ["Ewa", "jan"]
    assert not any("@" in m["name"] for m in both["members"])


# ── Cost ─────────────────────────────────────────────────────────────────────


async def test_a_fuller_page_needs_no_more_queries(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-PAG-006"""
    statements: list[str] = []

    def _record(_conn: object, _cursor: object, statement: str, *_rest: object) -> None:
        statements.append(statement)

    async def _queries() -> int:
        statements.clear()
        await _page(api_client, page_size=100, grouping="week")
        return len(statements)

    account_id, food_id = await _expenses(api_client, 3, datetime.date(2026, 1, 1))
    tag = (await api_client.post("/api/v1/tags/", json={"name": "Dom"})).json()
    await _post(
        api_client,
        {
            "account_id": account_id,
            "category_id": food_id,
            "amount": "10.00",
            "type": "expense",
            "date": "2026-01-05",
            "payee_name": "Lidl",
            "tag_ids": [tag["id"]],
        },
    )
    event.listen(db_engine.sync_engine, "before_cursor_execute", _record)
    try:
        few = await _queries()
        await _expenses(api_client, 60, datetime.date(2026, 2, 1), account="mBank")
        for n in range(5):
            await _post(
                api_client,
                {
                    "account_id": account_id,
                    "category_id": food_id,
                    "amount": "10.00",
                    "type": "expense",
                    "date": f"2026-04-0{n + 1}",
                    "payee_name": f"Sklep {n}",
                    "tag_ids": [tag["id"]],
                },
            )
        assert await _queries() == few
    finally:
        event.remove(db_engine.sync_engine, "before_cursor_execute", _record)


# ── Who may ask ──────────────────────────────────────────────────────────────


async def test_nobody_signed_out_reads_the_ledger(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-PAG-006"""
    for response in (
        await api_client_unauth.get(LEDGER),
        await api_client_unauth.get(f"{LEDGER}/members"),
        await api_client_unauth.post(f"{LEDGER}/net", json={"ids": [1]}),
    ):
        assert response.status_code == 401


async def test_another_familys_rows_are_not_there(world: World) -> None:
    """Covers: KAL-PAG-006, KAL-PAG-010"""
    jan = world.new_browser()
    await jan.sign_in(world.kowalscy)
    ewa = world.new_browser()
    await ewa.sign_in(world.nowakowie)
    token = await world.kowalscy.bearer_token()
    headers = {"Authorization": f"Bearer {token}"}
    account = (
        await jan.http.post(
            "/api/v1/accounts/", json={"name": "PKO Konto", "type": "checking"}, headers=headers
        )
    ).json()
    category = (
        await jan.http.post(
            "/api/v1/categories/", json={"name": "Jedzenie", "type": "expense"}, headers=headers
        )
    ).json()
    created = await jan.http.post(
        f"{TRANSACTIONS}/",
        json={
            "account_id": account["id"],
            "category_id": category["id"],
            "amount": "50.00",
            "type": "expense",
            "date": "2026-01-15",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    tx_id = created.json()["id"]

    assert [r["id"] for r in (await jan.http.get(LEDGER)).json()["rows"]] == [tx_id]
    assert (await ewa.http.get(LEDGER)).json()["rows"] == []
    proof = await ewa.proof()
    refused = await ewa.http.post(f"{LEDGER}/net", json={"ids": [tx_id]}, headers=proof)
    assert _error(refused) == (404, "errors.transaction.not_found_id")
