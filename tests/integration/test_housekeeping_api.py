# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/housekeeping`` and the automatic merges of ``/api/v1/payees/merges``.

Covers: KAL-DUP-004, KAL-DUP-007, KAL-DUP-008, KAL-DUP-009, KAL-DUP-010, KAL-DUP-013,
KAL-PID-012, KAL-PID-015

What a merge does to the rows is in ``test_dedupe_merges.py``.
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.i18n.catalog import translate
from kaleta.models.category import Category, CategoryType
from kaleta.models.payee import Payee
from kaleta.models.payee_merge import PayeeAutoMerge
from kaleta.models.transaction import Transaction, TransactionSplit
from kaleta.services.payee_merge_service import PayeeMergeService
from tests.integration.browser_sessions import World
from tests.integration.conftest import (
    create_account,
    create_category,
    create_payee,
    transaction_payload,
)

API = "/api/v1/housekeeping"
MERGES = "/api/v1/payees/merges"
TODAY = datetime.date.today()


async def _pay(client: AsyncClient, account: int, category: int, **changes: Any) -> int:
    body = {
        **transaction_payload(account, category),
        "amount": "41.50",
        "date": TODAY.isoformat(),
        "description": "Pasibus",
        **changes,
    }
    response = await client.post("/api/v1/transactions/", json=body)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def test_duplicates_are_listed_and_merged(api_client: AsyncClient) -> None:
    """Covers: KAL-DUP-004"""
    account = (await create_account(api_client, balance="0.00"))["id"]
    category = (await create_category(api_client))["id"]
    yesterday = (TODAY - datetime.timedelta(days=1)).isoformat()
    later = await _pay(api_client, account, category)
    home = (await create_category(api_client, name="Dom"))["id"]
    lunch = (await create_category(api_client, name="Obiady", parent_id=home))["id"]
    payee = (await create_payee(api_client, name="Pasibus"))["id"]
    first = await _pay(
        api_client, account, lunch, date=yesterday, description="PASIBUS 22", payee_id=payee
    )

    listed = (await api_client.get(f"{API}/transactions")).json()
    assert listed == {
        "total": 1,
        "groups": [
            {
                "keeper_id": first,
                "account": "Main Checking",
                "currency": "PLN",
                "balance_change": "41.50",
                "balance_changes": ["41.50"],
                "items": [
                    {
                        "id": first,
                        "date": yesterday,
                        "amount": "-41.50",
                        "description": "PASIBUS 22",
                        "payee": "Pasibus",
                        "category": "Dom → Obiady",
                    },
                    {
                        "id": later,
                        "date": TODAY.isoformat(),
                        "amount": "-41.50",
                        "description": "Pasibus",
                        "payee": None,
                        "category": "Food",
                    },
                ],
            }
        ],
    }

    body = {"keep_id": later, "merge_ids": [first]}
    merged = await api_client.post(f"{API}/transactions/merge", json=body)
    assert (merged.status_code, merged.json()) == (200, {"deleted": 1})
    balance = (await api_client.get(f"/api/v1/accounts/{account}")).json()["balance"]
    assert balance == "-41.50"

    again = await api_client.post(f"{API}/transactions/merge", json=body)
    assert again.status_code == 404
    assert again.json()["error"]["message_key"] == "errors.housekeeping.rows_gone"
    assert (await api_client.get(f"/api/v1/transactions/{later}")).status_code == 200


async def test_three_entries_change_the_balance_by_two(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-DUP-013, KAL-DUP-014 — and a split shows the categories of its lines."""
    account = (await create_account(api_client, currency="EUR"))["id"]
    category = (await create_category(api_client, name="Premia", type="income"))["id"]
    ids = [await _pay(api_client, account, category, type="income") for _ in range(3)]
    split = await session.get(Transaction, ids[1])
    assert split is not None
    split.is_split, split.category_id = True, None
    refund = (await create_category(api_client, name="Zwrot", type="income"))["id"]
    for line_category in (category, refund, category):
        line = TransactionSplit(
            transaction_id=split.id, category_id=line_category, amount=Decimal("10.00")
        )
        session.add(line)
    await session.commit()

    (group,) = (await api_client.get(f"{API}/transactions")).json()["groups"]

    assert (group["balance_change"], group["currency"]) == ("-83.00", "EUR")
    assert group["balance_changes"] == ["-41.50", "-83.00"]
    assert [item["category"] for item in group["items"]] == ["Premia", "Premia, Zwrot", "Premia"]


async def test_the_window_decides_how_far_back(api_client: AsyncClient) -> None:
    """Covers: KAL-DUP-004 — zero means a year, as in the settings."""
    account = (await create_account(api_client))["id"]
    category = (await create_category(api_client))["id"]
    long_ago = (TODAY - datetime.timedelta(days=100)).isoformat()
    for _ in range(2):
        await _pay(api_client, account, category, date=long_ago)

    async def _total(**params: int) -> int:
        response = await api_client.get(f"{API}/transactions", params=params)
        return int(response.json()["total"])

    assert [await _total(days=days) for days in (30, 101, 0)] == [0, 1, 1]
    assert await _total() == 1
    for days in (-1, 1826):
        response = await api_client.get(f"{API}/transactions", params={"days": days})
        assert response.status_code == 422


async def test_a_long_answer_is_cut_and_says_so(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-DUP-010"""
    for number in range(101):
        for name in (f"Zakupy {number}", f"ZAKUPY {number}"):
            session.add(Category(name=name, type=CategoryType.EXPENSE))
    await session.commit()
    body = (await api_client.get(f"{API}/categories")).json()
    assert (body["total"], len(body["groups"])) == (101, 100)


async def test_redundant_categories_are_listed_and_merged(api_client: AsyncClient) -> None:
    """Covers: KAL-DUP-007"""
    home = await create_category(api_client, name="Dom")
    garden = await create_category(api_client, name="Ogród", parent_id=home["id"])
    other = await create_category(api_client, name="ogrod")
    account = (await create_account(api_client))["id"]
    await _pay(api_client, account, other["id"])

    assert (await api_client.get(f"{API}/categories")).json() == {
        "total": 1,
        "groups": [
            {
                "keeper_id": other["id"],
                "shared_budget_months": 0,
                "items": [
                    {"id": other["id"], "label": "ogrod", "transaction_count": 1},
                    {"id": garden["id"], "label": "Dom → Ogród", "transaction_count": 0},
                ],
            }
        ],
    }
    body = {"keep_id": garden["id"], "merge_ids": [other["id"]]}
    merged = await api_client.post(f"{API}/categories/merge", json=body)
    assert (merged.status_code, merged.json()) == (200, {"deleted": 1})
    assert (await api_client.get(f"/api/v1/categories/{other['id']}")).status_code == 404


def _in_polish(error: dict[str, Any]) -> str:
    return translate("pl", error["message_key"], **error.get("params", {}))


async def test_a_refusal_is_told_in_the_members_language(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-DUP-008"""
    spending = await create_category(api_client, name="Premia")
    income = await create_category(api_client, name="premia", type="income")
    body = {"keep_id": spending["id"], "merge_ids": [income["id"]]}
    refused = await api_client.post(f"{API}/categories/merge", json=body)
    assert refused.status_code == 409
    error = refused.json()["error"]
    # The page looks the key up in the member's language, as here.
    assert _in_polish(error) == "Nie można scalić kategorii przychodów z kategorią wydatków."

    root = await session.get(Category, spending["id"])
    assert root is not None
    root.is_subscriptions_root = True
    await session.commit()
    other = await create_category(api_client, name="PREMIA")
    body = {"keep_id": other["id"], "merge_ids": [spending["id"]]}
    refused = await api_client.post(f"{API}/categories/merge", json=body)
    assert _in_polish(refused.json()["error"]) == (
        "Zachowaj „Premia”. Tej kategorii potrzebuje strona Subskrypcje."
    )


@pytest.mark.parametrize("path", ["transactions/merge", "categories/merge"])
@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"keep_id": 1, "merge_ids": []}, 422),
        ({"keep_id": 1, "merge_ids": list(range(2, 1003))}, 422),
        ({"keep_id": 1, "merge_ids": [2**31]}, 422),
        ({"keep_id": 0, "merge_ids": [2]}, 422),
        ({"keep_id": 1, "merge_ids": [1, 2]}, 422),
        ({"keep_id": 2_000_000_000, "merge_ids": [2_000_000_001]}, 404),
    ],
    ids=["none", "too-many", "too-large", "zero", "keeper", "unknown"],
)
async def test_a_merge_takes_a_bounded_list_of_real_ids(
    api_client: AsyncClient, path: str, body: dict[str, Any], status: int
) -> None:
    """Covers: KAL-DUP-009"""
    assert (await api_client.post(f"{API}/{path}", json=body)).status_code == status


async def test_payee_proposals_leave_out_pairs_of_a_group(api_client: AsyncClient) -> None:
    """Covers: KAL-PID-015"""
    names = ("Kwiaciarnia Magnolia Centrum", "Kwiaciarnia Magnolia Rynek")
    left, right = [(await create_payee(api_client, name=name))["id"] for name in names]
    twins = ("Decathlon Sport 1234", "Decathlon Sport 1987")
    grouped = [(await create_payee(api_client, name=name))["id"] for name in twins]
    account = (await create_account(api_client))["id"]
    category = (await create_category(api_client))["id"]
    await _pay(api_client, account, category, payee_id=left)

    body = (await api_client.get(f"{API}/payees")).json()

    assert body["total"] == 2
    assert [[item["id"] for item in group["items"]] for group in body["groups"]] == [grouped]
    (proposal,) = body["proposals"]
    assert proposal.pop("score") >= 0.75
    assert proposal == {
        "left_id": left,
        "left_name": names[0],
        "right_id": right,
        "right_name": names[1],
        "reason": "name",
        "left_tx_count": 1,
        "right_tx_count": 0,
    }
    pair = {"left_id": right, "right_id": left}
    assert (await api_client.post(f"{MERGES}/proposals/dismiss", json=pair)).status_code == 204
    assert (await api_client.get(f"{API}/payees")).json()["proposals"] == []


async def _auto_merge(client: AsyncClient, session: AsyncSession) -> tuple[int, int]:
    """Two payees merged by a scan: the kept payee's id, and the merge's."""
    for name in ("Rossmann Drogeria 12", "Rossmann Drogeria 13"):
        await create_payee(client, name=name)
    result = await PayeeMergeService(session).scan(auto_merge_threshold=0.92)
    (entry,) = result.merged
    return entry.keeper_id, entry.id


async def test_an_automatic_merge_is_listed_and_undone(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PID-012"""
    keeper, merge = await _auto_merge(api_client, session)
    (listed,) = (await api_client.get(f"{MERGES}/recent")).json()
    assert listed.pop("merged_at")
    assert listed == {
        "id": merge,
        "keeper_id": keeper,
        "keeper_name": "Rossmann Drogeria 12",
        "merged_name": "Rossmann Drogeria 13",
        "score": 0.96,
    }

    undone = await api_client.post(f"{MERGES}/{merge}/undo")
    assert (undone.status_code, undone.json()["name"]) == (200, "Rossmann Drogeria 13")
    assert (await api_client.get(f"{MERGES}/recent")).json() == []
    again = await api_client.post(f"{MERGES}/{merge}/undo")
    assert again.status_code == 404


async def test_an_old_merge_is_neither_listed_nor_undone(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PID-012"""
    _keeper, merge = await _auto_merge(api_client, session)
    record = await session.get(PayeeAutoMerge, merge)
    assert record is not None
    record.created_at -= datetime.timedelta(days=8)
    await session.commit()
    assert (await api_client.get(f"{MERGES}/recent")).json() == []
    refused = await api_client.post(f"{MERGES}/{merge}/undo")
    assert refused.status_code == 409
    assert refused.json()["error"]["message_key"] == "errors.payee.merge_undo_expired"


async def test_undo_ends_when_the_kept_payee_is_merged_on(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PID-012 — the page has the row still, and is told why it cannot."""
    keeper, merge = await _auto_merge(api_client, session)
    chain = await create_payee(api_client, name="Rossmann")
    body = {"keep_id": chain["id"], "merge_ids": [keeper]}
    assert (await api_client.post("/api/v1/payees/merge", json=body)).status_code == 200

    assert (await api_client.get(f"{MERGES}/recent")).json() == []
    refused = await api_client.post(f"{MERGES}/{merge}/undo")
    assert refused.status_code == 404
    assert refused.json()["error"]["message_key"] == "errors.payee.merge_not_found"
    assert await session.get(Payee, chain["id"]) is not None


ROUTES = [
    ("GET", f"{API}/transactions"),
    ("GET", f"{API}/payees"),
    ("GET", f"{API}/categories"),
    ("POST", f"{API}/transactions/merge"),
    ("POST", f"{API}/categories/merge"),
    ("GET", f"{MERGES}/recent"),
    ("POST", f"{MERGES}/1/undo"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-DUP-009"""
    body = {"keep_id": 1, "merge_ids": [2]} if path.endswith("/merge") else None
    assert (await api_client_unauth.request(method, path, json=body)).status_code == 401


async def test_rows_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-DUP-009"""
    http = world.new_browser().http
    # A bearer token rides on a browser its member has unlocked.
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    ids: list[int] = []
    for name in ("Ogród", "ogrod", "OGRÓD"):
        created = await http.post(
            "/api/v1/categories/", json={"name": name, "type": "expense"}, headers=theirs
        )
        ids.append(created.json()["id"])

    body = {"keep_id": ids[0], "merge_ids": ids[1:]}
    refused = await http.post(f"{API}/categories/merge", json=body, headers=ours)

    assert refused.status_code == 404
    assert (await http.get(f"{API}/categories", headers=ours)).json()["total"] == 0
    kept = (await http.get(f"{API}/categories", headers=theirs)).json()["groups"]
    assert [len(group["items"]) for group in kept] == [3]
