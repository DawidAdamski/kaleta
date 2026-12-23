# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the transaction form of the SPA needs of ``/api/v1/transactions``.

Every refusal a member can cause from the form names its field and a key in
both languages; the split remainder is worked out on the server; a planned
transfer settles its occurrence.

Covers: KAL-SPL-002, KAL-TXN-004

Names, amounts and dates are made up.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient

from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.transaction_service import TransactionService
from tests.conftest import make_session_factory
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category

TX = "/api/v1/transactions"


async def _world(client: AsyncClient) -> dict[str, int]:
    mkonto = await create_account(client, name="mKonto", balance="0.00", currency="PLN")
    euro = await create_account(client, name="Konto EUR", balance="0.00", currency="EUR")
    food = await create_category(client, name="Spożywcze", type="expense")
    return {"mkonto": mkonto["id"], "euro": euro["id"], "food": food["id"]}


def _expense(w: dict[str, int], **changes: Any) -> dict[str, Any]:
    return {
        "account_id": w["mkonto"],
        "category_id": w["food"],
        "amount": "214.50",
        "type": "expense",
        "date": "2026-11-03",
        "description": "LIDL",
        **changes,
    }


def _refused(resp: Any, status: int, key: str, field: str | None) -> dict[str, Any]:
    assert resp.status_code == status, resp.text
    error: dict[str, Any] = resp.json()["error"]
    assert error.get("message_key") == key, error
    assert error.get("field") == field, error
    return error


# --- Refusals of a new row, at their field ------------------------------------------


async def test_a_new_expense_needs_a_category(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-004"""
    w = await _world(api_client)
    resp = await api_client.post(f"{TX}/", json=_expense(w, category_id=None))
    _refused(resp, 422, "errors.transaction.type_requires_category", "category_id")


async def test_split_lines_that_do_not_add_up_say_what_is_left(api_client: AsyncClient) -> None:
    """Covers: KAL-SPL-002"""
    w = await _world(api_client)
    lines = [{"category_id": w["food"], "amount": "180.00"}, {"amount": "20.00"}]
    body = _expense(w, category_id=None, is_split=True, splits=lines)
    error = _refused(
        await api_client.post(f"{TX}/", json=body),
        422,
        "errors.transaction.split_sum_mismatch",
        "splits",
    )
    assert error["params"] == {"amount": "214.50", "remaining": "+14.50"}
    assert (await api_client.get(f"{TX}/")).json()["total"] == 0


async def test_a_split_needs_lines_and_no_category_of_its_own(api_client: AsyncClient) -> None:
    w = await _world(api_client)
    no_lines = _expense(w, category_id=None, is_split=True, splits=[])
    _refused(
        await api_client.post(f"{TX}/", json=no_lines),
        422,
        "errors.transaction.split_needs_at_least_one",
        "splits",
    )
    line = [{"category_id": w["food"], "amount": "214.50"}]
    own = _expense(w, is_split=True, splits=line)
    _refused(
        await api_client.post(f"{TX}/", json=own),
        422,
        "errors.transaction.split_no_category",
        "category_id",
    )


async def test_a_balanced_split_is_stored(api_client: AsyncClient) -> None:
    """Covers: KAL-SPL-002"""
    w = await _world(api_client)
    lines = [{"category_id": w["food"], "amount": "180.00"}, {"amount": "34.50"}]
    resp = await api_client.post(
        f"{TX}/", json=_expense(w, category_id=None, is_split=True, splits=lines)
    )
    assert resp.status_code == 201, resp.text
    assert len(resp.json()["splits"]) == 2


async def test_an_edit_of_lines_that_do_not_add_up_is_refused_at_them(
    api_client: AsyncClient,
) -> None:
    w = await _world(api_client)
    created = (await api_client.post(f"{TX}/", json=_expense(w))).json()
    lines = [{"category_id": w["food"], "amount": "200.00"}]
    resp = await api_client.put(f"{TX}/{created['id']}", json={"is_split": True, "splits": lines})
    error = _refused(resp, 422, "errors.transaction.split_sum_mismatch", "splits")
    assert error["params"]["remaining"] == "+14.50"


@pytest.mark.parametrize(
    ("changes", "key", "field"),
    [
        ({"date": ""}, "errors.field.date", "date"),
        ({"date": None}, None, "date"),
        ({"account_id": 0}, "errors.field.choose", "account_id"),
    ],
    ids=["empty-date", "null-date", "no-account"],
)
async def test_a_field_left_empty_is_refused_with_a_key(
    api_client: AsyncClient, changes: dict[str, Any], key: str | None, field: str
) -> None:
    w = await _world(api_client)
    resp = await api_client.post(f"{TX}/", json=_expense(w, **changes))
    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["field"] == field
    if key is not None:
        assert error["message_key"] == key


async def test_a_missing_field_is_required(api_client: AsyncClient) -> None:
    w = await _world(api_client)
    body = _expense(w)
    del body["date"]
    _refused(await api_client.post(f"{TX}/", json=body), 422, "errors.field.required", "date")


async def test_a_bound_comes_back_with_its_value(api_client: AsyncClient) -> None:
    w = await _world(api_client)
    body = {"from_account_id": w["mkonto"], "to_account_id": w["euro"], "date": "2026-11-03"}
    resp = await api_client.post(f"{TX}/transfers", json={**body, "amount": "0.00"})
    error = _refused(resp, 422, "errors.field.above", "amount")
    assert error["params"]["gt"] == "0"


# --- Transfers -------------------------------------------------------------------------


async def test_a_transfer_to_the_same_account_is_refused_at_the_target(
    api_client: AsyncClient,
) -> None:
    w = await _world(api_client)
    body = {"from_account_id": w["mkonto"], "to_account_id": w["mkonto"], "amount": "5.00"}
    resp = await api_client.post(f"{TX}/transfers", json={**body, "date": "2026-11-03"})
    _refused(resp, 422, "errors.transaction.transfer_different_accounts", "to_account_id")


async def test_two_currencies_need_a_rate(api_client: AsyncClient) -> None:
    w = await _world(api_client)
    body = {"from_account_id": w["mkonto"], "to_account_id": w["euro"], "amount": "100.00"}
    resp = await api_client.post(f"{TX}/transfers", json={**body, "date": "2026-11-03"})
    error = _refused(resp, 422, "errors.transaction.transfer_needs_rate", "exchange_rate")
    assert error["params"] == {"from_currency": "PLN", "to_currency": "EUR"}


async def _plan(client: AsyncClient, w: dict[str, int]) -> int:
    resp = await client.post(
        "/api/v1/planned-transactions/",
        json={
            "name": "Na oszczędności",
            "amount": "500.00",
            "type": "transfer",
            "account_id": w["mkonto"],
            "target_account_id": w["savings"],
            "frequency": "monthly",
            "start_date": "2026-11-10",
        },
    )
    assert resp.status_code == 201, resp.text
    plan_id: int = resp.json()["id"]
    return plan_id


async def test_a_planned_transfer_settles_its_occurrence(
    api_client: AsyncClient, db_engine: Any
) -> None:
    w = await _world(api_client)
    savings = await create_account(api_client, name="Oszczędności", balance="0.00")
    w["savings"] = savings["id"]
    plan = await _plan(api_client, w)
    body = {
        "from_account_id": w["mkonto"],
        "to_account_id": w["savings"],
        "amount": "500.00",
        "date": "2026-11-10",
        "planned_transaction_id": plan,
    }
    resp = await api_client.post(f"{TX}/transfers", json=body)
    assert resp.status_code == 201, resp.text
    assert resp.json()["outgoing"]["planned_transaction_id"] == plan
    assert resp.json()["incoming"]["planned_transaction_id"] is None
    # Posting the occurrence now finds the transfer: it is settled, not posted again.
    async with make_session_factory(db_engine)() as session:
        posted = await PlannedTransactionService(session).post_occurrence(
            plan, datetime.date(2026, 11, 10)
        )
    assert posted.id == resp.json()["outgoing"]["id"]
    # The same occurrence twice would be two rows for one: refused, nothing stored.
    again = await api_client.post(f"{TX}/transfers", json=body)
    _refused(again, 409, "errors.transaction.planned_already_posted", "planned_transaction_id")
    assert (await api_client.get(f"{TX}/")).json()["total"] == 2


async def test_a_plan_that_is_not_there_is_refused(api_client: AsyncClient) -> None:
    w = await _world(api_client)
    savings = await create_account(api_client, name="Oszczędności", balance="0.00")
    body = {
        "from_account_id": w["mkonto"],
        "to_account_id": savings["id"],
        "amount": "500.00",
        "date": "2026-11-10",
        "planned_transaction_id": 999_999,
    }
    resp = await api_client.post(f"{TX}/transfers", json=body)
    _refused(resp, 404, "errors.transaction.planned_not_found", "planned_transaction_id")
    resp = await api_client.post(f"{TX}/", json=_expense(w, planned_transaction_id=999_999))
    _refused(resp, 404, "errors.transaction.planned_not_found", "planned_transaction_id")
    assert (await api_client.get(f"{TX}/")).json()["total"] == 0


async def test_a_transfer_settles_only_its_own_plans_occurrences(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-038

    A row of another account or a day the plan never falls on settles nothing: refused."""
    w = await _world(api_client)
    savings = await create_account(api_client, name="Oszczędności", balance="0.00")
    w["savings"] = savings["id"]
    plan = await _plan(api_client, w)
    body = {
        "from_account_id": w["mkonto"],
        "to_account_id": w["savings"],
        "amount": "500.00",
        "date": "2026-11-17",
        "planned_transaction_id": plan,
    }
    resp = await api_client.post(f"{TX}/transfers", json=body)
    _refused(resp, 422, "errors.transaction.planned_not_an_occurrence", "date")
    other_side = {**body, "date": "2026-11-10", "from_account_id": w["savings"]}
    other_side["to_account_id"] = w["mkonto"]
    resp = await api_client.post(f"{TX}/transfers", json=other_side)
    _refused(resp, 422, "errors.transaction.planned_mismatch", "planned_transaction_id")
    # An expense row cannot settle a transfer plan either.
    resp = await api_client.post(
        f"{TX}/",
        json=_expense(w, planned_transaction_id=plan, date="2026-11-10"),
    )
    _refused(resp, 422, "errors.transaction.planned_mismatch", "planned_transaction_id")
    assert (await api_client.get(f"{TX}/")).json()["total"] == 0


@pytest.mark.parametrize("field", ["planned_transaction_id", "linked_transaction_id"])
async def test_an_update_refuses_a_link_out_of_range_at_its_field(
    api_client: AsyncClient, field: str
) -> None:
    w = await _world(api_client)
    row = await api_client.post(f"{TX}/", json=_expense(w))
    assert row.status_code == 201, row.text
    resp = await api_client.put(f"{TX}/{row.json()['id']}", json={field: 2**40})
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["field"] == field


async def test_a_lost_race_for_an_occurrence_is_a_conflict(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-PLN-038

    Two posts of one occurrence at once: the check passed for both, the database kept one."""
    w = await _world(api_client)
    savings = await create_account(api_client, name="Oszczędności", balance="0.00")
    w["savings"] = savings["id"]
    plan = await _plan(api_client, w)
    body = {
        "from_account_id": w["mkonto"],
        "to_account_id": w["savings"],
        "amount": "500.00",
        "date": "2026-11-10",
        "planned_transaction_id": plan,
    }
    assert (await api_client.post(f"{TX}/transfers", json=body)).status_code == 201

    async def passes(*_args: Any, **_kwargs: Any) -> None:
        return None

    # The second post's check ran before the first one stored its row.
    monkeypatch.setattr(TransactionService, "_check_planned", passes)
    again = await api_client.post(f"{TX}/transfers", json=body)
    _refused(again, 409, "errors.transaction.planned_already_posted", "planned_transaction_id")
    assert (await api_client.get(f"{TX}/")).json()["total"] == 2


async def test_a_lost_race_for_an_expense_occurrence_is_a_conflict(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-PLN-038

    The same race on a plain row: the database keeps one, the other gets 409."""
    w = await _world(api_client)
    plan = await api_client.post(
        "/api/v1/planned-transactions/",
        json={
            "name": "Czynsz",
            "amount": "1500.00",
            "type": "expense",
            "account_id": w["mkonto"],
            "category_id": w["food"],
            "frequency": "monthly",
            "start_date": "2026-11-05",
        },
    )
    assert plan.status_code == 201, plan.text
    body = _expense(w, date="2026-11-05", planned_transaction_id=plan.json()["id"])
    assert (await api_client.post(f"{TX}/", json=body)).status_code == 201

    async def passes(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(TransactionService, "_check_planned", passes)
    again = await api_client.post(f"{TX}/", json=body)
    _refused(again, 409, "errors.transaction.planned_already_posted", "planned_transaction_id")
    assert (await api_client.get(f"{TX}/")).json()["total"] == 1


async def test_a_plan_id_out_of_range_is_refused_at_its_field(api_client: AsyncClient) -> None:
    w = await _world(api_client)
    resp = await api_client.post(f"{TX}/", json=_expense(w, planned_transaction_id=2**40))
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["field"] == "planned_transaction_id"


async def test_a_plan_of_another_family_is_not_there(world: World) -> None:
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}

    async def accounts(headers: dict[str, str]) -> list[int]:
        ids = []
        for name in ("mKonto", "Oszczędności"):
            resp = await http.post(
                "/api/v1/accounts/",
                json={"name": name, "type": "checking", "balance": "0.00", "currency": "PLN"},
                headers=headers,
            )
            ids.append(resp.json()["id"])
        return ids

    their_from, their_to = await accounts(theirs)
    plan = await http.post(
        "/api/v1/planned-transactions/",
        json={
            "name": "Na oszczędności",
            "amount": "500.00",
            "type": "transfer",
            "account_id": their_from,
            "target_account_id": their_to,
            "frequency": "monthly",
            "start_date": "2026-11-10",
        },
        headers=theirs,
    )
    assert plan.status_code == 201, plan.text
    our_from, our_to = await accounts(ours)
    resp = await http.post(
        f"{TX}/transfers",
        json={
            "from_account_id": our_from,
            "to_account_id": our_to,
            "amount": "500.00",
            "date": "2026-11-10",
            "planned_transaction_id": plan.json()["id"],
        },
        headers=ours,
    )
    assert resp.status_code == 404, resp.text


# --- A row that is gone ------------------------------------------------------------------


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
async def test_a_row_that_is_gone_says_so_in_both_languages(
    api_client: AsyncClient, method: str
) -> None:
    kwargs: dict[str, Any] = {"json": {"description": "x"}} if method == "PUT" else {}
    resp = await api_client.request(method, f"{TX}/999999", **kwargs)
    _refused(resp, 404, "errors.transaction.not_found", None)


# --- The split remainder -------------------------------------------------------------------


async def test_the_server_says_what_the_lines_leave(api_client: AsyncClient) -> None:
    """Covers: KAL-SPL-002"""
    resp = await api_client.post(
        f"{TX}/split-balance", json={"amount": "214.50", "lines": ["180.00", "20.00"]}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"remaining": "14.50", "balanced": False, "last_line": "34.50"}


async def test_lines_that_add_up_are_balanced(api_client: AsyncClient) -> None:
    resp = await api_client.post(
        f"{TX}/split-balance", json={"amount": "214.50", "lines": ["180.00", "34.50"]}
    )
    assert resp.json() == {"remaining": "0.00", "balanced": True, "last_line": None}


async def test_an_empty_line_counts_as_nothing(api_client: AsyncClient) -> None:
    resp = await api_client.post(
        f"{TX}/split-balance", json={"amount": "214.50", "lines": ["180.00", None]}
    )
    assert resp.json() == {"remaining": "34.50", "balanced": False, "last_line": "34.50"}


async def test_lines_over_the_amount_cannot_be_filled_from_the_last(
    api_client: AsyncClient,
) -> None:
    resp = await api_client.post(
        f"{TX}/split-balance", json={"amount": "100.00", "lines": ["150.00", "10.00"]}
    )
    assert resp.json() == {"remaining": "-60.00", "balanced": False, "last_line": None}


@pytest.mark.parametrize(
    "body",
    [
        {"amount": "100.00", "lines": ["1.00"] * 1001},
        {"amount": "abc", "lines": []},
        {"amount": "100.00", "lines": ["x"]},
    ],
    ids=["over-1000-lines", "no-amount", "a-line-no-amount"],
)
async def test_a_balance_of_what_is_no_money_is_refused(
    api_client: AsyncClient, body: dict[str, Any]
) -> None:
    resp = await api_client.post(f"{TX}/split-balance", json=body)
    assert resp.status_code == 422, resp.text


async def test_a_balance_needs_a_member(api_client_unauth: AsyncClient) -> None:
    resp = await api_client_unauth.post(f"{TX}/split-balance", json={"amount": "1.00", "lines": []})
    assert resp.status_code == 401
