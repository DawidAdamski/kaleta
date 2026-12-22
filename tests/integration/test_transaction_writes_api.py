# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rules of ``/api/v1/transactions`` writes that guard the ledger's money.

Covers: KAL-TXN-024, KAL-TXN-025, KAL-TXN-026, KAL-TXN-027, KAL-TXN-028, KAL-TXN-029,
KAL-TXN-030, KAL-TXN-031, KAL-TXN-032, KAL-TXN-033

Names, amounts and dates are the literals of those scenarios. What a delete does to the
rows that point at a transaction is in ``test_transaction_delete.py``.
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import TransactionService
from tests.conftest import make_session_factory
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, create_payee

TX = "/api/v1/transactions"


async def _world(client: AsyncClient) -> dict[str, int]:
    mkonto = await create_account(client, name="mKonto", balance="0.00")
    savings = await create_account(client, name="Oszczędności", balance="0.00")
    food = await create_category(client, name="Spożywcze", type="expense")
    transport = await create_category(client, name="Transport", type="expense")
    salary = await create_category(client, name="Wynagrodzenie", type="income")
    return {
        "mkonto": mkonto["id"],
        "savings": savings["id"],
        "food": food["id"],
        "transport": transport["id"],
        "salary": salary["id"],
    }


def _expense(w: dict[str, int], **changes: Any) -> dict[str, Any]:
    return {
        "account_id": w["mkonto"],
        "category_id": w["food"],
        "amount": "45.99",
        "type": "expense",
        "date": "2026-11-03",
        "description": "LIDL WARSZAWA",
        **changes,
    }


async def _post(client: AsyncClient, body: dict[str, Any]) -> dict[str, Any]:
    resp = await client.post(f"{TX}/", json=body)
    assert resp.status_code == 201, resp.text
    created: dict[str, Any] = resp.json()
    return created


def _refusal(resp: Any, status: int, key: str, field: str | None = None) -> None:
    assert resp.status_code == status, resp.text
    error = resp.json()["error"]
    assert error["message_key"] == key, error
    if field is not None:
        assert error["field"] == field, error


async def _transfer(client: AsyncClient, w: dict[str, int]) -> tuple[int, int]:
    resp = await client.post(
        f"{TX}/transfers",
        json={
            "from_account_id": w["mkonto"],
            "to_account_id": w["savings"],
            "amount": "200.00",
            "date": "2026-11-05",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["outgoing"]["id"], resp.json()["incoming"]["id"]


async def _imported(db_engine: Any, w: dict[str, int], **changes: Any) -> int:
    """A row stored the way an import stores it: no rule of a form checks it."""
    factory = make_session_factory(db_engine)
    async with factory() as session:
        row = TransactionCreate.model_validate(_expense(w, **changes))
        (staged,) = TransactionService(session).stage_bulk([row])
        await session.flush()
        new_id = staged.id
        await session.commit()
    return new_id


async def _total(client: AsyncClient) -> int:
    total: int = (await client.get(f"{TX}/")).json()["total"]
    return total


# ── KAL-TXN-024: an amount is more than zero ─────────────────────────────


@pytest.mark.parametrize("amount", ["0.00", "-12.50"])
async def test_a_new_amount_must_be_above_zero(api_client: AsyncClient, amount: str) -> None:
    """Covers: KAL-TXN-024"""
    w = await _world(api_client)
    resp = await api_client.post(f"{TX}/", json=_expense(w, amount=amount))
    _refusal(resp, 422, "errors.transaction.amount_positive", "amount")
    assert await _total(api_client) == 0


async def test_a_bulk_row_of_zero_stores_nothing(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-024"""
    w = await _world(api_client)
    rows = [_expense(w), _expense(w, amount="0.00")]
    resp = await api_client.post(f"{TX}/bulk", json={"transactions": rows})
    _refusal(resp, 422, "errors.transaction.amount_positive")
    assert await _total(api_client) == 0


async def test_a_changed_amount_must_be_above_zero(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-024"""
    w = await _world(api_client)
    row = await _post(api_client, _expense(w))
    resp = await api_client.put(f"{TX}/{row['id']}", json={"amount": "0.00"})
    _refusal(resp, 422, "errors.transaction.amount_positive", "amount")
    # A null leaves the amount as it is, as it does every required field.
    resp = await api_client.put(f"{TX}/{row['id']}", json={"amount": None})
    assert resp.status_code == 200, resp.text
    assert (await api_client.get(f"{TX}/{row['id']}")).json()["amount"] == "45.99"


async def test_a_stored_zero_stays_editable(api_client: AsyncClient, db_engine: Any) -> None:
    """Covers: KAL-TXN-024"""
    w = await _world(api_client)
    zero = await _imported(db_engine, w, amount="0.00")
    body = _expense(w, amount="0.00", description="Weryfikacja karty")
    resp = await api_client.put(f"{TX}/{zero}", json=body)
    assert resp.status_code == 200, resp.text
    assert (resp.json()["amount"], resp.json()["description"]) == ("0.00", "Weryfikacja karty")
    resp = await api_client.put(f"{TX}/{zero}", json={"amount": "-1.00"})
    _refusal(resp, 422, "errors.transaction.amount_positive", "amount")


# ── KAL-TXN-025: a category goes on rows of its own type ─────────────────


async def test_an_expense_refuses_an_income_category(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025"""
    w = await _world(api_client)
    resp = await api_client.post(f"{TX}/", json=_expense(w, category_id=w["salary"]))
    _refusal(resp, 422, "errors.transaction.category_type_mismatch", "category_id")
    assert resp.json()["error"]["params"] == {"category_type": "income"}
    assert await _total(api_client) == 0


async def test_a_category_that_does_not_exist_is_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025"""
    w = await _world(api_client)
    resp = await api_client.post(f"{TX}/", json=_expense(w, category_id=2_000_000))
    _refusal(resp, 422, "errors.transaction.category_not_found", "category_id")


async def test_a_split_line_refuses_a_category_of_the_other_type(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025"""
    w = await _world(api_client)
    lines = [
        {"category_id": w["food"], "amount": "30.00"},
        {"category_id": w["salary"], "amount": "15.99"},
    ]
    split = _expense(w, category_id=None, is_split=True, splits=lines)
    resp = await api_client.post(f"{TX}/", json=split)
    _refusal(resp, 422, "errors.transaction.category_type_mismatch", "splits")

    lines[1]["category_id"] = w["transport"]
    row = await _post(api_client, split)
    lines[1]["category_id"] = w["salary"]
    resp = await api_client.put(f"{TX}/{row['id']}", json={"splits": lines})
    _refusal(resp, 422, "errors.transaction.category_type_mismatch", "splits")


async def test_a_new_type_needs_a_category_of_that_type(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025"""
    w = await _world(api_client)
    row = await _post(api_client, _expense(w))
    resp = await api_client.put(f"{TX}/{row['id']}", json={"type": "income"})
    _refusal(resp, 422, "errors.transaction.category_type_mismatch", "category_id")
    resp = await api_client.put(
        f"{TX}/{row['id']}", json={"type": "income", "category_id": w["salary"]}
    )
    assert resp.status_code == 200, resp.text
    assert (resp.json()["type"], resp.json()["category_id"]) == ("income", w["salary"])


async def test_a_new_transfer_takes_no_category(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025"""
    w = await _world(api_client)
    leg = _expense(w, type="transfer", transfer_direction="out")
    resp = await api_client.post(f"{TX}/", json=leg)
    _refusal(resp, 422, "errors.transaction.transfer_no_category", "category_id")


async def test_an_old_row_of_the_wrong_type_stays_editable(
    api_client: AsyncClient, db_engine: Any
) -> None:
    """Covers: KAL-TXN-025"""
    w = await _world(api_client)
    old = await _imported(db_engine, w, category_id=w["salary"])
    body = _expense(w, category_id=w["salary"], description="LIDL — zakupy")
    resp = await api_client.put(f"{TX}/{old}", json=body)
    assert resp.status_code == 200, resp.text
    assert resp.json()["description"] == "LIDL — zakupy"


# ── KAL-TXN-026: a plain expense keeps its category ──────────────────────


async def test_a_plain_expense_keeps_its_category(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-026"""
    w = await _world(api_client)
    row = await _post(api_client, _expense(w))
    resp = await api_client.put(f"{TX}/{row['id']}", json={"category_id": None})
    _refusal(resp, 422, "errors.transaction.type_requires_category", "category_id")
    assert (await api_client.get(f"{TX}/{row['id']}")).json()["category_id"] == w["food"]


# ── KAL-TXN-027: editing a transfer keeps its payee ──────────────────────


async def test_editing_a_transfer_keeps_its_payee(api_client: AsyncClient, db_engine: Any) -> None:
    """Covers: KAL-TXN-027"""
    w = await _world(api_client)
    payee = (await create_payee(api_client, name="Jan Kowalski"))["id"]
    out_id, _in_id = await _transfer(api_client, w)
    factory = make_session_factory(db_engine)
    async with factory() as session:
        leg = await session.get(Transaction, out_id)
        assert leg is not None
        leg.payee_id = payee
        await session.commit()

    body = {"description": "Na wakacje", "payee_id": None, "category_id": None}
    resp = await api_client.put(f"{TX}/{out_id}", json=body)
    assert resp.status_code == 200, resp.text
    saved = resp.json()
    assert (saved["description"], saved["payee_name"], saved["category_id"]) == (
        "Na wakacje",
        "Jan Kowalski",
        None,
    )

    resp = await api_client.put(f"{TX}/{out_id}", json={"category_id": w["food"]})
    _refusal(resp, 422, "errors.transaction.transfer_no_category", "category_id")


# ── KAL-TXN-028 and 029: deleting a selection ────────────────────────────


async def test_a_selection_goes_all_at_once(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-028"""
    w = await _world(api_client)
    tag = (await api_client.post("/api/v1/tags/", json={"name": "wakacje"})).json()["id"]
    lines = [
        {"category_id": w["food"], "amount": "30.00"},
        {"category_id": w["transport"], "amount": "15.99"},
    ]
    ids = [
        (await _post(api_client, _expense(w)))["id"],
        (await _post(api_client, _expense(w, category_id=None, is_split=True, splits=lines)))["id"],
        (await _post(api_client, _expense(w, tag_ids=[tag])))["id"],
    ]

    resp = await api_client.post(f"{TX}/bulk/delete", json={"transaction_ids": ids})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"deleted_count": 3, "deleted_ids": sorted(ids)}
    assert await _total(api_client) == 0


async def test_a_selection_with_a_row_gone_deletes_nothing(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-028"""
    w = await _world(api_client)
    first = (await _post(api_client, _expense(w)))["id"]
    gone = (await _post(api_client, _expense(w)))["id"]
    assert (await api_client.delete(f"{TX}/{gone}")).status_code == 204

    resp = await api_client.post(f"{TX}/bulk/delete", json={"transaction_ids": [first, gone]})

    _refusal(resp, 404, "errors.transaction.rows_gone")
    assert await _total(api_client) == 1


@pytest.mark.parametrize(
    "ids",
    [[], list(range(1, 1002)), [2**31]],
    ids=["none", "over-1000", "over-int32"],
)
async def test_a_selection_is_bounded(api_client: AsyncClient, ids: list[int]) -> None:
    """Covers: KAL-TXN-028"""
    resp = await api_client.post(f"{TX}/bulk/delete", json={"transaction_ids": ids})
    assert resp.status_code == 422, resp.text


async def test_bulk_delete_needs_a_member(api_client_unauth: AsyncClient) -> None:
    """Covers: KAL-TXN-028"""
    resp = await api_client_unauth.post(f"{TX}/bulk/delete", json={"transaction_ids": [1]})
    assert resp.status_code == 401


async def test_rows_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-TXN-028"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    account = await http.post(
        "/api/v1/accounts/",
        json={"name": "mKonto", "type": "checking", "balance": "0.00", "currency": "PLN"},
        headers=theirs,
    )
    category = await http.post(
        "/api/v1/categories/", json={"name": "Spożywcze", "type": "expense"}, headers=theirs
    )
    w = {"mkonto": account.json()["id"], "food": category.json()["id"]}
    created = await http.post(f"{TX}/", json=_expense(w), headers=theirs)
    their_id = created.json()["id"]

    refused = await http.post(
        f"{TX}/bulk/delete", json={"transaction_ids": [their_id]}, headers=ours
    )

    assert refused.status_code == 404
    assert (await http.get(f"{TX}/{their_id}", headers=theirs)).status_code == 200


async def test_deleting_one_side_deletes_the_transfer(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-029"""
    w = await _world(api_client)
    out_id, in_id = await _transfer(api_client, w)

    resp = await api_client.post(f"{TX}/bulk/delete", json={"transaction_ids": [out_id]})

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"deleted_count": 2, "deleted_ids": sorted([out_id, in_id])}
    assert await _total(api_client) == 0
    accounts = (await api_client.get("/api/v1/accounts/")).json()
    balances = {a["name"]: a["balance"] for a in accounts}
    assert (balances["mKonto"], balances["Oszczędności"]) == ("0.00", "0.00")


async def test_deleting_one_side_alone_deletes_the_transfer(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-029 — it was a 500 (the other side's foreign key) before."""
    w = await _world(api_client)
    out_id, in_id = await _transfer(api_client, w)

    assert (await api_client.delete(f"{TX}/{in_id}")).status_code == 204

    assert (await api_client.get(f"{TX}/{out_id}")).status_code == 404
    assert await _total(api_client) == 0


# ── KAL-TXN-030: a stale save ────────────────────────────────────────────


async def test_a_stale_save_says_when(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-030"""
    w = await _world(api_client)
    loaded = await _post(api_client, _expense(w))
    elsewhere = await api_client.put(f"{TX}/{loaded['id']}", json={"description": "LIDL"})
    assert elsewhere.status_code == 200

    resp = await api_client.put(
        f"{TX}/{loaded['id']}",
        json={"description": "LIDL WARSZAWA 2", "expected_updated_at": loaded["updated_at"]},
    )

    assert resp.status_code == 409, resp.text
    error = resp.json()["error"]
    assert error["code"] == "stale_write"
    assert error["message"] == "This transaction was changed elsewhere a moment ago."
    assert error["message_key"] == "errors.transaction.stale_write_elsewhere"
    changed_at = datetime.datetime.fromisoformat(error["params"]["changed_at"])
    assert changed_at == datetime.datetime.fromisoformat(elsewhere.json()["updated_at"])


# ── KAL-TXN-031: a transfer between two currencies ───────────────────────


@pytest.mark.parametrize(
    ("query", "answer"),
    [
        (
            {"amount": "100.00", "exchange_rate": "0.2315"},
            {"amount": "100.00", "exchange_rate": "0.231500", "to_amount": "23.15"},
        ),
        (
            {"amount": "100.00", "to_amount": "23.00"},
            {"amount": "100.00", "exchange_rate": "0.230000", "to_amount": "23.00"},
        ),
        (
            {"amount": "3.00", "to_amount": "10.00"},
            {"amount": "3.00", "exchange_rate": "3.333333", "to_amount": "10.00"},
        ),
    ],
)
async def test_the_server_works_out_the_other_side(
    api_client: AsyncClient, query: dict[str, str], answer: dict[str, str]
) -> None:
    """Covers: KAL-TXN-031"""
    resp = await api_client.get(f"{TX}/transfers/quote", params=query)
    assert resp.status_code == 200, resp.text
    assert resp.json() == answer


@pytest.mark.parametrize(
    "query",
    [{"amount": "100.00"}, {"amount": "0.00", "exchange_rate": "0.2315"}],
    ids=["neither", "zero"],
)
async def test_a_quote_needs_an_amount_and_one_side(
    api_client: AsyncClient, query: dict[str, str]
) -> None:
    """Covers: KAL-TXN-031"""
    resp = await api_client.get(f"{TX}/transfers/quote", params=query)
    assert resp.status_code == 422, resp.text


def test_the_dialog_and_the_route_round_alike() -> None:
    """Covers: KAL-TXN-031 — one definition, in Decimal."""
    quote = TransactionService.transfer_quote(Decimal("100.00"), exchange_rate=Decimal("0.2315"))
    assert (quote.exchange_rate, quote.to_amount) == (Decimal("0.231500"), Decimal("23.15"))


# ── KAL-TXN-032: a payee's last booking of the same type ─────────────────


async def test_a_payee_offers_its_last_booking_of_the_type(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-032"""
    w = await _world(api_client)
    payee = (await create_payee(api_client, name="Jan Kowalski"))["id"]
    await _post(api_client, _expense(w, payee_id=payee, date="2026-11-02"))
    income = _expense(w, payee_id=payee, type="income", category_id=w["salary"])
    await _post(api_client, income | {"date": "2026-11-10"})

    typed = await api_client.get(f"/api/v1/payees/{payee}/last-used", params={"type": "expense"})
    any_type = await api_client.get(f"/api/v1/payees/{payee}/last-used")

    assert typed.status_code == 200, typed.text
    assert typed.json()["category_id"] == w["food"]
    assert any_type.json()["category_id"] == w["salary"]
    wrong = await api_client.get(f"/api/v1/payees/{payee}/last-used", params={"type": "transfer"})
    assert wrong.status_code == 422


# ── KAL-TXN-033: a rule suggestion with the update ───────────────────────


async def test_a_changed_category_brings_a_rule_suggestion(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-033"""
    w = await _world(api_client)
    zabka = (await create_payee(api_client, name="Żabka"))["id"]
    for _ in range(3):
        await _post(api_client, _expense(w, payee_id=zabka))
    fourth = await _post(api_client, _expense(w, payee_id=zabka, category_id=w["transport"]))

    moved = await api_client.put(f"{TX}/{fourth['id']}", json={"category_id": w["food"]})
    again = await api_client.put(f"{TX}/{fourth['id']}", json={"description": "Żabka 24h"})

    assert moved.status_code == 200, moved.text
    assert moved.json()["rule_suggestion"] == {
        "pattern": "Żabka",
        "category_id": w["food"],
        "category_name": "Spożywcze",
        "match_count": 4,
    }
    assert again.json()["rule_suggestion"] is None


async def test_a_split_save_brings_no_suggestion(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-033"""
    w = await _world(api_client)
    zabka = (await create_payee(api_client, name="Żabka"))["id"]
    for _ in range(4):
        await _post(api_client, _expense(w, payee_id=zabka))
    row = await _post(api_client, _expense(w, payee_id=zabka, category_id=w["transport"]))
    lines = [
        {"category_id": w["food"], "amount": "30.00"},
        {"category_id": w["transport"], "amount": "15.99"},
    ]
    resp = await api_client.put(f"{TX}/{row['id']}", json={"is_split": True, "splits": lines})
    assert resp.status_code == 200, resp.text
    assert resp.json()["rule_suggestion"] is None


async def test_rows_keep_their_type_in_the_database(
    api_client: AsyncClient, db_engine: Any
) -> None:
    """Covers: KAL-TXN-025 — the refused saves above changed nothing."""
    w = await _world(api_client)
    row = await _post(api_client, _expense(w))
    await api_client.put(f"{TX}/{row['id']}", json={"type": "income"})
    factory = make_session_factory(db_engine)
    async with factory() as session:
        stored = (
            await session.execute(select(Transaction.type).where(Transaction.id == row["id"]))
        ).scalar_one()
    assert stored == TransactionType.EXPENSE


# ── What the database would refuse is refused first ──────────────────────


async def test_an_amount_the_column_cannot_hold_is_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-024 — at its field, not as a server error."""
    w = await _world(api_client)
    resp = await api_client.post(f"{TX}/", json=_expense(w, amount="99999999999999.00"))
    _refusal(resp, 422, "errors.field.amount_too_large", "amount")


@pytest.mark.parametrize("field", ["account_id", "payee_id"])
async def test_an_account_or_payee_that_is_not_there_is_refused(
    api_client: AsyncClient, field: str
) -> None:
    """Covers: KAL-TXN-025 — on a new row and on a change, at its field."""
    w = await _world(api_client)
    key = {"account_id": "account_not_found", "payee_id": "payee_not_found"}[field]
    created = await api_client.post(f"{TX}/", json=_expense(w, **{field: 2_000_000_000}))
    _refusal(created, 404, f"errors.transaction.{key}", field)
    row = await _post(api_client, _expense(w))
    changed = await api_client.put(f"{TX}/{row['id']}", json={field: 2_000_000_000})
    _refusal(changed, 404, f"errors.transaction.{key}", field)


async def test_a_null_in_a_required_field_changes_nothing(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025 — the type, account, amount and date stay as they were."""
    w = await _world(api_client)
    row = await _post(api_client, _expense(w))
    body = {"type": None, "account_id": None, "amount": None, "date": None, "notes": "Paragon"}
    changed = await api_client.put(f"{TX}/{row['id']}", json=body)
    assert changed.status_code == 200, changed.text
    after = changed.json()
    kept = ("type", "account_id", "amount", "date")
    assert {key: after[key] for key in kept} == {key: row[key] for key in kept}
    assert after["notes"] == "Paragon"


# ── A transfer has no lines; a rate and an id stop where their column does ─


async def test_a_transfer_is_never_split(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025 — split lines would give a transfer categories."""
    w = await _world(api_client)
    lines = [
        {"category_id": w["food"], "amount": "30.00"},
        {"category_id": w["transport"], "amount": "15.99"},
    ]
    leg = _expense(w, type="transfer", transfer_direction="out", category_id=None)
    created = await api_client.post(f"{TX}/", json=leg | {"is_split": True, "splits": lines})
    _refusal(created, 422, "errors.transaction.transfer_not_split", "splits")

    split = await _post(api_client, _expense(w, category_id=None, is_split=True, splits=lines))
    turned = await api_client.put(f"{TX}/{split['id']}", json={"type": "transfer"})
    _refusal(turned, 422, "errors.transaction.transfer_not_split", "splits")
    plain = await _post(api_client, _expense(w))
    with_lines = {"type": "transfer", "category_id": None, "splits": lines}
    resp = await api_client.put(f"{TX}/{plain['id']}", json=with_lines)
    _refusal(resp, 422, "errors.transaction.transfer_not_split", "splits")
    stored = (await api_client.get(f"{TX}/{split['id']}")).json()
    assert (stored["type"], stored["is_split"], len(stored["splits"])) == ("expense", True, 2)

    # Unsplit in the same save, it may become a transfer: its lines go.
    unsplit = {"type": "transfer", "is_split": False, "category_id": None}
    resp = await api_client.put(f"{TX}/{split['id']}", json=unsplit)
    assert resp.status_code == 200, resp.text
    assert (resp.json()["type"], resp.json()["is_split"], resp.json()["splits"]) == (
        "transfer",
        False,
        [],
    )


async def _eur(client: AsyncClient) -> int:
    account = await create_account(client, name="Revolut EUR", balance="0.00", currency="EUR")
    return int(account["id"])


async def test_a_rate_is_stored_and_echoed_to_six_places(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-031"""
    w = await _world(api_client)
    body = {
        "from_account_id": w["mkonto"],
        "to_account_id": await _eur(api_client),
        "amount": "100.00",
        "date": "2026-11-05",
        "exchange_rate": "0.2315",
    }
    resp = await api_client.post(f"{TX}/transfers", json=body)
    assert resp.status_code == 201, resp.text
    legs = resp.json()
    assert (legs["outgoing"]["exchange_rate"], legs["incoming"]["amount"]) == ("0.231500", "23.15")

    seven = await api_client.post(f"{TX}/transfers", json=body | {"exchange_rate": "0.2315001"})
    _refusal(seven, 422, "errors.transaction.exchange_rate_invalid", "exchange_rate")


@pytest.mark.parametrize("route", ["transfers", "transactions"])
async def test_a_rate_beyond_its_column_is_refused(api_client: AsyncClient, route: str) -> None:
    """Covers: KAL-TXN-031 — at the field, not as a server error."""
    w = await _world(api_client)
    if route == "transfers":
        url, body = (
            f"{TX}/transfers",
            {
                "from_account_id": w["mkonto"],
                "to_account_id": await _eur(api_client),
                "amount": "100.00",
                "date": "2026-11-05",
            },
        )
    else:
        url, body = f"{TX}/", _expense(w)
    resp = await api_client.post(url, json=body | {"exchange_rate": "10000000000"})
    _refusal(resp, 422, "errors.transaction.exchange_rate_invalid", "exchange_rate")


async def test_what_arrives_beyond_its_column_is_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-031"""
    w = await _world(api_client)
    body = {
        "from_account_id": w["mkonto"],
        "to_account_id": await _eur(api_client),
        "amount": "9999999999.00",
        "date": "2026-11-05",
        "exchange_rate": "100000",
    }
    resp = await api_client.post(f"{TX}/transfers", json=body)
    _refusal(resp, 422, "errors.transaction.to_amount_too_large", "exchange_rate")
    assert await _total(api_client) == 0

    quote = {"amount": "9999999999.00", "exchange_rate": "100000"}
    resp = await api_client.get(f"{TX}/transfers/quote", params=quote)
    _refusal(resp, 422, "errors.transaction.to_amount_too_large", "exchange_rate")
    quote = {"amount": "0.01", "to_amount": "99999999.00"}
    resp = await api_client.get(f"{TX}/transfers/quote", params=quote)
    _refusal(resp, 422, "errors.transaction.exchange_rate_invalid", "to_amount")
    quote = {"amount": "100.00", "exchange_rate": "0.2315001"}
    resp = await api_client.get(f"{TX}/transfers/quote", params=quote)
    _refusal(resp, 422, "errors.transaction.exchange_rate_invalid", "exchange_rate")


@pytest.mark.parametrize("field", ["account_id", "category_id", "payee_id"])
async def test_an_id_beyond_int32_is_refused(api_client: AsyncClient, field: str) -> None:
    """Covers: KAL-TXN-025 — a 422 at the field, not a server error."""
    w = await _world(api_client)
    created = await api_client.post(f"{TX}/", json=_expense(w, **{field: 2**31}))
    assert created.status_code == 422, created.text
    assert created.json()["error"]["field"] == field
    row = await _post(api_client, _expense(w))
    changed = await api_client.put(f"{TX}/{row['id']}", json={field: 2**31})
    assert changed.status_code == 422, changed.text
    assert changed.json()["error"]["field"] == field


async def test_line_tag_and_account_ids_beyond_int32_are_refused(api_client: AsyncClient) -> None:
    """Covers: KAL-TXN-025"""
    w = await _world(api_client)
    lines = [{"category_id": 2**31, "amount": "45.99"}]
    split = _expense(w, category_id=None, is_split=True, splits=lines)
    assert (await api_client.post(f"{TX}/", json=split)).status_code == 422
    assert (await api_client.post(f"{TX}/", json=_expense(w, tag_ids=[2**31]))).status_code == 422
    row = await _post(api_client, _expense(w))
    tagged = await api_client.put(f"{TX}/{row['id']}", json={"tag_ids": [2**31]})
    assert tagged.status_code == 422, tagged.text
    transfer = {
        "from_account_id": 2**31,
        "to_account_id": w["savings"],
        "amount": "10.00",
        "date": "2026-11-05",
    }
    assert (await api_client.post(f"{TX}/transfers", json=transfer)).status_code == 422
