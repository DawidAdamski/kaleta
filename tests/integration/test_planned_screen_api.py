# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the Planned Transactions screen asks of ``/api/v1/planned-transactions``.

The list with its names and next dates, the rules of a plan with their refusals at
the field, "Post due" and the price changes. Names and figures are invented.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine

from kaleta.exceptions import ConflictError
from kaleta.services import planned_transaction_service
from kaleta.services.planned_transaction_service import (
    PlannedTransactionService,
    overdue_window_days,
)
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, create_payee

BASE = "/api/v1/planned-transactions"
TODAY = datetime.date.today()


def _error(response: Response) -> dict[str, Any]:
    error: dict[str, Any] = response.json()["error"]
    return error


def _plan(account_id: int, **overrides: Any) -> dict[str, Any]:
    return {
        "name": "Abonament RTV",
        "amount": "27.30",
        "type": "expense",
        "account_id": account_id,
        "frequency": "monthly",
        "start_date": "2099-01-15",
        **overrides,
    }


async def _create(client: AsyncClient, body: dict[str, Any]) -> dict[str, Any]:
    response = await client.post(f"{BASE}/", json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


async def _payee_names(client: AsyncClient) -> list[str]:
    return [payee["name"] for payee in (await client.get("/api/v1/payees/")).json()]


# ── The list ─────────────────────────────────────────────────────────────────


async def test_the_list_names_what_a_plan_points_to(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-005, KAL-PLN-006"""
    main = await create_account(api_client, name="PKO Konto")
    savings = await create_account(api_client, name="mBank Oszczędności")
    media = await create_category(api_client, name="Media")
    pay = await create_category(api_client, name="Wypłata", type="income")
    await _create(
        api_client,
        _plan(
            main["id"], category_id=media["id"], payee_name="Poczta Polska", end_date="2099-12-31"
        ),
    )
    await _create(
        api_client,
        _plan(
            main["id"],
            name="Przelew na oszczędności",
            amount="500.00",
            type="transfer",
            target_account_id=savings["id"],
            start_date="2099-02-10",
        ),
    )
    await _create(
        api_client,
        _plan(
            main["id"],
            name="Pensja",
            amount="7200.00",
            type="income",
            category_id=pay["id"],
            start_date="2020-01-10",
            end_date="2020-06-30",
        ),
    )

    response = await api_client.get(f"{BASE}/")

    assert response.status_code == 200
    rows = {row["name"]: row for row in response.json()}
    assert [row["name"] for row in response.json()] == [
        "Pensja",
        "Abonament RTV",
        "Przelew na oszczędności",
    ]
    rtv = rows["Abonament RTV"]
    assert (rtv["account_name"], rtv["category_name"], rtv["payee_name"]) == (
        "PKO Konto",
        "Media",
        "Poczta Polska",
    )
    assert (rtv["signed_amount"], rtv["end_date"], rtv["next_occurrence"]) == (
        "-27.30",
        "2099-12-31",
        "2099-01-15",
    )
    transfer = rows["Przelew na oszczędności"]
    assert (transfer["target_account_name"], transfer["signed_amount"]) == (
        "mBank Oszczędności",
        "-500.00",
    )
    # An income is written above zero; a plan that has ended has no next date.
    assert (rows["Pensja"]["signed_amount"], rows["Pensja"]["next_occurrence"]) == ("7200.00", None)

    paused = await api_client.get(f"{BASE}/", params={"active": "false"})
    assert paused.json() == []


async def test_a_longer_list_needs_no_more_queries(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-PLN-006"""
    statements: list[str] = []

    def _record(_conn: object, _cursor: object, statement: str, *_rest: object) -> None:
        statements.append(statement)

    async def _queries() -> int:
        statements.clear()
        assert (await api_client.get(f"{BASE}/")).status_code == 200
        return len(statements)

    main = await create_account(api_client, name="PKO Konto")
    savings = await create_account(api_client, name="Konto Cel")
    await _create(api_client, _plan(main["id"], payee_name="Orange"))
    await api_client.get(f"{BASE}/")
    event.listen(db_engine.sync_engine, "before_cursor_execute", _record)
    try:
        with_one = await _queries()
        for name in ("Czynsz", "Prąd", "Woda", "Przelew"):
            target = {"type": "transfer", "target_account_id": savings["id"]}
            extra = target if name == "Przelew" else {"payee_name": f"Dostawca {name}"}
            await _create(api_client, _plan(main["id"], name=name, **extra))
        assert await _queries() == with_one + 1  # the accounts transfers arrive on
    finally:
        event.remove(db_engine.sync_engine, "before_cursor_execute", _record)


# ── The rules of a plan ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("change", "field", "message_key"),
    [
        ({"name": "   "}, "name", "errors.planned_transaction.name_required"),
        ({"amount": "0.004"}, "amount", "errors.field.above"),
        ({"end_date": "2099-01-14"}, "end_date", "errors.planned_transaction.end_before_start"),
        ({"interval": 367}, "interval", "errors.planned_transaction.interval_too_large"),
        ({"interval": 0}, "interval", "errors.field.at_least"),
        ({"account_id": 0}, "account_id", "errors.field.choose"),
        ({"description": "x" * 256}, "description", "errors.field.too_long"),
    ],
    ids=["blank-name", "no-amount", "ends-first", "long-step", "no-step", "no-account", "long"],
)
async def test_a_plan_that_breaks_a_rule_is_refused_at_its_field(
    api_client: AsyncClient, change: dict[str, Any], field: str, message_key: str
) -> None:
    """Covers: KAL-PLN-001"""
    main = await create_account(api_client, name="PKO Konto")

    response = await api_client.post(f"{BASE}/", json={**_plan(main["id"]), **change})

    assert response.status_code == 422, response.text
    assert (_error(response)["field"], _error(response)["message_key"]) == (field, message_key)
    assert (await api_client.get(f"{BASE}/")).json() == []


async def test_text_and_amounts_are_cleaned_before_they_are_kept(api_client: AsyncClient) -> None:
    """Covers: KAL-UIX-006 — 49.006 typed is 49.01 kept."""
    main = await create_account(api_client, name="PKO Konto")

    created = await _create(
        api_client, _plan(main["id"], name="  Netflix  ", amount="49.006", description="  ")
    )

    assert (created["name"], created["amount"], created["description"]) == (
        "Netflix",
        "49.01",
        None,
    )


@pytest.mark.parametrize(
    ("change", "message_key"),
    [
        ({"type": "income"}, "errors.planned_transaction.category_not_income"),
        ({"type": "transfer"}, "errors.planned_transaction.category_on_transfer"),
    ],
)
async def test_a_category_follows_the_type_of_the_plan(
    api_client: AsyncClient, change: dict[str, Any], message_key: str
) -> None:
    """Covers: KAL-PLN-028"""
    main = await create_account(api_client, name="PKO Konto")
    media = await create_category(api_client, name="Media")

    refused = await api_client.post(
        f"{BASE}/", json=_plan(main["id"], category_id=media["id"], **change)
    )

    assert refused.status_code == 422, refused.text
    assert (_error(refused)["field"], _error(refused)["message_key"]) == (
        "category_id",
        message_key,
    )
    plan = await _create(api_client, _plan(main["id"], category_id=media["id"]))
    edit = await api_client.put(f"{BASE}/{plan['id']}", json=change)
    assert (edit.status_code, _error(edit)["message_key"]) == (422, message_key)


async def test_a_transfer_goes_to_another_account(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-006"""
    main = await create_account(api_client, name="PKO Konto")
    body = _plan(main["id"], type="transfer", target_account_id=main["id"])

    refused = await api_client.post(f"{BASE}/", json=body)

    assert refused.status_code == 422, refused.text
    assert (_error(refused)["field"], _error(refused)["message_key"]) == (
        "target_account_id",
        "transactions.dest_same_as_src",
    )
    gone = await api_client.post(f"{BASE}/", json={**body, "target_account_id": 999_999})
    assert (_error(gone)["field"], _error(gone)["message_key"]) == (
        "target_account_id",
        "errors.field.choose",
    )


async def test_an_edit_may_not_end_a_plan_before_it_starts(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-005"""
    main = await create_account(api_client, name="PKO Konto")
    plan = await _create(api_client, _plan(main["id"]))

    refused = await api_client.put(f"{BASE}/{plan['id']}", json={"end_date": "2099-01-01"})

    assert refused.status_code == 422
    assert (_error(refused)["field"], _error(refused)["message_key"]) == (
        "end_date",
        "errors.planned_transaction.end_before_start",
    )
    moved = await api_client.put(
        f"{BASE}/{plan['id']}", json={"start_date": "2098-12-01", "end_date": "2099-01-01"}
    )
    assert moved.status_code == 200, moved.text


async def test_a_payee_typed_by_name_is_found_or_made(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-029"""
    main = await create_account(api_client, name="PKO Konto")
    known = await create_payee(api_client, name="Spółdzielnia Pod Lipami")

    plan = await _create(api_client, _plan(main["id"], payee_name="Spółdzielnia Pod Lipami"))
    assert plan["payee_id"] == known["id"]

    edit = await api_client.put(f"{BASE}/{plan['id']}", json={"payee_name": "Wodociągi Miejskie"})
    assert edit.status_code == 200, edit.text
    assert edit.json()["payee_id"] not in (None, known["id"])
    assert "Wodociągi Miejskie" in await _payee_names(api_client)


async def test_a_refused_plan_leaves_no_payee_behind(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-PLN-029 — the payee is made, then the plan fails: neither is kept."""
    main = await create_account(api_client, name="PKO Konto")

    def _fail(**_values: object) -> None:
        raise ConflictError("somebody was faster")

    monkeypatch.setattr(planned_transaction_service, "PlannedTransaction", _fail)
    response = await api_client.post(f"{BASE}/", json=_plan(main["id"], payee_name="Gazownia"))

    assert response.status_code == 409
    assert "Gazownia" not in await _payee_names(api_client)


# ── Post due ─────────────────────────────────────────────────────────────────


async def test_post_due_posts_what_is_due_once(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-015"""
    main = await create_account(api_client, name="PKO Konto")
    start = (TODAY - datetime.timedelta(days=14)).isoformat()
    plan = await _create(api_client, _plan(main["id"], frequency="weekly", start_date=start))
    url = f"{BASE}/{plan['id']}/post-due"

    first = await api_client.post(url, params={"lookback_days": 30})
    again = await api_client.post(url)

    assert (first.status_code, first.json()) == (200, {"posted": 3})
    assert again.json() == {"posted": 0}
    ledger = await api_client.get("/api/v1/transactions/", params={"account_ids": [main["id"]]})
    assert ledger.json()["total"] == 3


async def test_post_due_of_a_paused_plan_posts_nothing(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-007"""
    main = await create_account(api_client, name="PKO Konto")
    start = (TODAY - datetime.timedelta(days=3)).isoformat()
    plan = await _create(api_client, _plan(main["id"], start_date=start, is_active=False))

    response = await api_client.post(f"{BASE}/{plan['id']}/post-due")

    assert response.json() == {"posted": 0}


@pytest.mark.parametrize("days", [0, 181])
async def test_post_due_looks_back_a_bounded_time(api_client: AsyncClient, days: int) -> None:
    """Covers: KAL-PLN-015"""
    main = await create_account(api_client, name="PKO Konto")
    plan = await _create(api_client, _plan(main["id"]))

    response = await api_client.post(
        f"{BASE}/{plan['id']}/post-due", params={"lookback_days": days}
    )

    assert response.status_code == 422


async def test_post_due_that_fails_half_way_posts_nothing(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-PLN-015"""
    main = await create_account(api_client, name="PKO Konto")
    start = (TODAY - datetime.timedelta(days=14)).isoformat()
    plan = await _create(api_client, _plan(main["id"], frequency="weekly", start_date=start))
    real = PlannedTransactionService._ensure_posted
    calls: list[datetime.date] = []

    async def _second_fails(
        service: PlannedTransactionService, planned_id: int, day: datetime.date
    ) -> object:
        calls.append(day)
        if len(calls) == 2:
            raise ConflictError("the database went away")
        return await real(service, planned_id, day)

    monkeypatch.setattr(PlannedTransactionService, "_ensure_posted", _second_fails)
    response = await api_client.post(f"{BASE}/{plan['id']}/post-due")

    assert response.status_code == 409
    ledger = await api_client.get("/api/v1/transactions/", params={"account_ids": [main["id"]]})
    assert ledger.json()["total"] == 0


@pytest.mark.parametrize(
    ("stored", "given"),
    [(0, 30), (None, 30), (-5, 30), ("soon", 30), (True, 30), (14, 14), (60.0, 60), (999, 180)],
)
def test_the_window_of_post_due_is_cleaned_up(stored: object, given: int) -> None:
    """Covers: KAL-PLN-015 — what Settings kept; zero has always meant 30 days."""
    assert overdue_window_days(stored) == given


# ── Price changes ────────────────────────────────────────────────────────────


async def test_a_changed_price_is_offered_and_taken(api_client: AsyncClient) -> None:
    """Covers: KAL-REC-004"""
    main = await create_account(api_client, name="PKO Konto")
    media = await create_category(api_client, name="Streaming")
    netflix = await create_payee(api_client, name="Netflix")
    plan = await _create(
        api_client, _plan(main["id"], name="Netflix", amount="49.99", payee_id=netflix["id"])
    )
    charge = {
        "account_id": main["id"],
        "category_id": media["id"],
        "payee_id": netflix["id"],
        "amount": "54.99",
        "type": "expense",
        "date": TODAY.isoformat(),
        "description": "Netflix",
    }
    assert (await api_client.post("/api/v1/transactions/", json=charge)).status_code == 201

    drifts = (await api_client.get(f"{BASE}/price-drifts")).json()

    assert [
        (d["planned_id"], d["planned_amount"], d["payment_amount"], d["change_pct"]) for d in drifts
    ] == [(plan["id"], "49.99", "54.99", "10.0")]
    url = f"{BASE}/{plan['id']}/accept-price"
    assert (await api_client.post(url, json={"amount": "0"})).status_code == 422
    taken = await api_client.post(url, json={"amount": "54.99"})
    assert (taken.status_code, taken.json()["amount"]) == (200, "54.99")
    assert (await api_client.get(f"{BASE}/price-drifts")).json() == []


async def test_a_plan_that_is_gone_is_404(api_client: AsyncClient) -> None:
    """Covers: KAL-PLN-015"""
    for response in (
        await api_client.post(f"{BASE}/999999/post-due"),
        await api_client.post(f"{BASE}/999999/accept-price", json={"amount": "1.00"}),
    ):
        assert response.status_code == 404
        assert _error(response)["message_key"] == "errors.transaction.planned_not_found"


# ── Who may ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"{BASE}/"),
        ("GET", f"{BASE}/price-drifts"),
        ("POST", f"{BASE}/1/post-due"),
        ("POST", f"{BASE}/1/accept-price"),
    ],
)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-PLN-015"""
    body = {"amount": "1.00"} if path.endswith("accept-price") else None
    assert (await api_client_unauth.request(method, path, json=body)).status_code == 401


async def test_plans_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-PLN-015"""
    http = world.new_browser().http
    # A bearer token rides on a browser its member has unlocked.
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    account = await http.post(
        "/api/v1/accounts/",
        json={"name": "Konto Nowaków", "type": "checking", "balance": "0", "currency": "PLN"},
        headers=theirs,
    )
    start = (TODAY - datetime.timedelta(days=3)).isoformat()
    created = await http.post(
        f"{BASE}/", json=_plan(account.json()["id"], start_date=start), headers=theirs
    )
    plan_id = created.json()["id"]

    assert (await http.get(f"{BASE}/", headers=ours)).json() == []
    for response in (
        await http.post(f"{BASE}/{plan_id}/post-due", headers=ours),
        await http.post(f"{BASE}/{plan_id}/accept-price", json={"amount": "1.00"}, headers=ours),
    ):
        assert response.status_code == 404
    [kept] = (await http.get(f"{BASE}/", headers=theirs)).json()
    assert kept["amount"] == "27.30"
    ledger = await http.get("/api/v1/transactions/", headers=theirs)
    assert ledger.json()["total"] == 0
