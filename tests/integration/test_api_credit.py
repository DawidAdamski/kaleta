# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/credit``: the cards and loans the Credit page shows, and every write it makes.

Covers: KAL-CRD-009, KAL-CRD-010, KAL-CRD-011, KAL-CRD-012, KAL-CRD-013, KAL-CRD-014,
KAL-CRD-015

Names and amounts are the literals of the KAL-CRD scenarios.
"""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ValidationError
from kaleta.models.credit import CreditCardProfile
from kaleta.services import credit_service
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, transaction_payload

BASE = "/api/v1/credit"


def _months_ago(months: int) -> datetime.date:
    today = datetime.date.today()
    total = today.year * 12 + today.month - 1 - months
    return datetime.date(total // 12, total % 12 + 1, 1)


async def _card(client: AsyncClient, **body: Any) -> dict[str, Any]:
    created = await client.post(f"{BASE}/cards", json=body)
    assert created.status_code == 201, created.text
    card: dict[str, Any] = created.json()
    return card


async def _refusal(response: Any) -> tuple[int, str | None, str | None]:
    error = response.json()["error"]
    return response.status_code, error.get("field"), error.get("message_key")


async def _credit_account_with_expenses(client: AsyncClient, name: str) -> int:
    """A credit account that owes 750.50 from two expenses, and no card."""
    account = (await create_account(client, name=name, type="credit", balance="0.00"))["id"]
    category = (await create_category(client, name=f"Zakupy {name}"))["id"]
    for amount in ("400.00", "350.50"):
        body = transaction_payload(account, category, amount=amount, description="Zakup kartą")
        created = await client.post("/api/v1/transactions/", json=body)
        assert created.status_code == 201, created.text
    return int(account)


async def _account_names(client: AsyncClient) -> list[str]:
    return [a["name"] for a in (await client.get("/api/v1/accounts/")).json()]


async def test_add_a_card_with_its_new_account(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-011"""
    card = await _card(
        api_client,
        name="  Karta  ",
        credit_limit="5000",
        owed="1250",
        payment_due_day=25,
        apr="19.99",
    )
    assert (card["account_name"], card["current_balance"], card["credit_limit"]) == (
        "Karta",
        "1250.00",
        "5000.00",
    )
    assert (card["utilization_pct"], card["utilization_level"]) == ("0.2500", "low")
    assert (card["min_payment"], card["payment_due_day"], card["apr"]) == ("30.00", 25, "19.99")
    accounts = (await api_client.get("/api/v1/accounts/")).json()
    account = next(a for a in accounts if a["id"] == card["account_id"])
    assert (account["type"], account["balance"]) == ("credit", "-1250.00")
    listed = (await api_client.get(f"{BASE}/cards")).json()
    assert [c["id"] for c in listed] == [card["id"]]


async def test_a_card_is_refused_at_its_field(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-011"""
    cases: list[tuple[dict[str, Any], str, str]] = [
        ({"name": "   ", "credit_limit": "5000"}, "name", "credit.err_name_required"),
        ({"credit_limit": "5000"}, "name", "credit.err_name_required"),
        ({"name": "Karta", "credit_limit": "0"}, "credit_limit", "credit.err_limit_required"),
        ({"name": "Karta", "credit_limit": "10", "owed": "-1"}, "owed", "errors.field.at_least"),
        ({"name": "Karta", "credit_limit": "10", "apr": "100.01"}, "apr", "credit.err_apr_range"),
        ({"name": "K" * 101, "credit_limit": "10"}, "name", "errors.field.too_long"),
        (
            {"name": "Karta", "credit_limit": "10", "payment_due_day": 29},
            "payment_due_day",
            "credit.err_day_range",
        ),
    ]
    before = await _account_names(api_client)
    for body, field, key in cases:
        status, got_field, got_key = await _refusal(
            await api_client.post(f"{BASE}/cards", json=body)
        )
        assert (status, got_field) == (422, field), body
        assert got_key == key, body
    assert await _account_names(api_client) == before


async def test_how_much_of_the_limit_is_used(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-014"""
    levels = {}
    for owed in ("299.99", "300.00", "699.99", "700.00", "1200.00"):
        card = await _card(api_client, name=f"Karta {owed}", credit_limit="1000", owed=owed)
        levels[owed] = (card["utilization_pct"], card["utilization_level"])
    assert levels == {
        "299.99": ("0.3000", "medium"),
        "300.00": ("0.3000", "medium"),
        "699.99": ("0.7000", "high"),
        "700.00": ("0.7000", "high"),
        "1200.00": ("1.2000", "high"),
    }
    under = await _card(api_client, name="Karta 299", credit_limit="1000", owed="299.00")
    assert (under["utilization_pct"], under["utilization_level"]) == ("0.2990", "low")


async def test_add_a_card_to_an_existing_account_with_transactions(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-009"""
    account = await _credit_account_with_expenses(api_client, "mKarta")
    free = (await api_client.get(f"{BASE}/accounts")).json()
    assert [(a["id"], a["name"], a["balance"]) for a in free] == [(account, "mKarta", "-750.50")]
    before = await _account_names(api_client)

    # A name and an amount owed are for a new account; with one chosen they do nothing.
    card = await _card(api_client, account_id=account, name="Nie ta", owed="9", credit_limit="3000")
    assert (card["account_id"], card["account_name"]) == (account, "mKarta")
    assert (card["current_balance"], card["utilization_pct"]) == ("750.50", "0.2502")
    assert await _account_names(api_client) == before
    assert (await api_client.get(f"{BASE}/accounts")).json() == []


async def test_a_card_goes_only_on_a_credit_account_without_one(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-013"""
    card = await _card(api_client, name="Karta", credit_limit="5000")
    checking = (await create_account(api_client, name="Konto osobiste"))["id"]
    loan = await api_client.post(f"{BASE}/loans", json={"name": "Kredyt", "principal": "9000"})
    assert loan.status_code == 201, loan.text

    cases = [
        (card["account_id"], 409, "credit.err_account_taken"),
        (loan.json()["account_id"], 409, "credit.err_account_taken"),
        (checking, 422, "credit.err_not_credit_account"),
        (2**31 - 1, 422, "credit.err_account_gone"),
    ]
    for account_id, status, key in cases:
        body = {"account_id": account_id, "credit_limit": "100"}
        refused = await api_client.post(f"{BASE}/cards", json=body)
        assert await _refusal(refused) == (status, "account_id", key), account_id
    too_large = await api_client.post(
        f"{BASE}/cards", json={"account_id": 2**31, "credit_limit": "1"}
    )
    assert too_large.status_code == 422
    assert len((await api_client.get(f"{BASE}/cards")).json()) == 1


async def test_move_a_card_to_an_existing_account_with_transactions(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-CRD-010"""
    empty = await _card(api_client, name="Pusta karta", credit_limit="3000")
    assert empty["current_balance"] == "0.00"
    real = await _credit_account_with_expenses(api_client, "mKarta")

    moved = await api_client.patch(
        f"{BASE}/cards/{empty['id']}", json={"account_id": real, "credit_limit": "1500"}
    )
    assert moved.status_code == 200, moved.text
    card = moved.json()
    assert (card["id"], card["account_id"], card["account_name"]) == (empty["id"], real, "mKarta")
    assert (card["current_balance"], card["credit_limit"], card["utilization_level"]) == (
        "750.50",
        "1500.00",
        "medium",
    )
    # The empty account stays, without a card now, for the member to delete.
    free = (await api_client.get(f"{BASE}/accounts")).json()
    assert [a["name"] for a in free] == ["Pusta karta"]

    other = await _card(api_client, name="Druga karta", credit_limit="100")
    taken = await api_client.patch(f"{BASE}/cards/{other['id']}", json={"account_id": real})
    assert await _refusal(taken) == (409, "account_id", "credit.err_account_taken")
    gone = await api_client.patch(f"{BASE}/cards/{2**31 - 1}", json={"credit_limit": "1"})
    assert await _refusal(gone) == (404, None, "credit.err_card_gone")
    same = await api_client.patch(f"{BASE}/cards/{empty['id']}", json={"account_id": real})
    assert same.status_code == 200, same.text


async def test_change_a_cards_terms(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-015"""
    card = await _card(
        api_client,
        name="Karta Visa",
        credit_limit="5000.00",
        statement_day=10,
        payment_due_day=25,
        apr="20.00",
    )

    changed = await api_client.patch(
        f"{BASE}/cards/{card['id']}",
        json={
            "credit_limit": "8000.00",
            "statement_day": 5,
            "payment_due_day": 20,
            "apr": "18.50",
            "min_payment_floor": "50.00",
        },
    )

    assert changed.status_code == 200, changed.text
    [shown] = (await api_client.get(f"{BASE}/cards")).json()
    assert (
        shown["credit_limit"],
        shown["statement_day"],
        shown["payment_due_day"],
        shown["apr"],
        shown["min_payment_floor"],
    ) == ("8000.00", 5, 20, "18.50", "50.00")
    assert shown["account_id"] == card["account_id"]


async def test_a_second_card_saved_at_the_same_moment_is_a_conflict(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-CRD-013 — the unique constraint wins a race the account lock missed.

    The commit is made to fail as the database does when another request put a card
    on the account first: the answer is a conflict at the field, and no account stays.
    """
    before = await _account_names(api_client)
    real_commit = AsyncSession.commit

    async def taken(session: AsyncSession) -> None:
        # Only the commit that would save the new card fails; every other one runs.
        if not any(isinstance(row, CreditCardProfile) for row in session.new):
            await real_commit(session)
            return
        raise IntegrityError("INSERT", {}, Exception("uq_credit_card_profile_account"))

    monkeypatch.setattr(AsyncSession, "commit", taken)
    response = await api_client.post(f"{BASE}/cards", json={"name": "Karta", "credit_limit": "10"})

    assert await _refusal(response) == (409, "account_id", "credit.err_account_taken_now")
    assert await _account_names(api_client) == before


async def test_add_a_loan_and_read_its_schedule(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-012"""
    start = _months_ago(3)
    created = await api_client.post(
        f"{BASE}/loans",
        json={
            "name": "Kredyt",
            "principal": "12000",
            "apr": "6",
            "term_months": 12,
            "start_date": start.isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    loan = created.json()
    assert (loan["monthly_payment"], loan["remaining_balance"]) == ("1032.80", "9066.99")
    assert (loan["months_elapsed"], loan["progress"], loan["term_months"]) == (3, "0.2500", 12)
    accounts = (await api_client.get("/api/v1/accounts/")).json()
    account = next(a for a in accounts if a["id"] == loan["account_id"])
    assert (account["name"], account["type"], account["balance"]) == (
        "Kredyt",
        "credit",
        "-12000.00",
    )

    schedule = await api_client.get(f"{BASE}/loans/{loan['id']}/schedule", params={"limit": 6})
    assert schedule.status_code == 200, schedule.text
    body = schedule.json()
    assert (body["total"], len(body["rows"])) == (12, 6)
    first, sixth = body["rows"][0], body["rows"][5]
    assert (first["principal_paid"], first["interest_paid"], first["remaining_principal"]) == (
        "972.80",
        "60.00",
        "11027.20",
    )
    assert (sixth["month"], sixth["remaining_principal"]) == (6, "6089.76")
    whole = (await api_client.get(f"{BASE}/loans/{loan['id']}/schedule")).json()
    assert len(whole["rows"]) == 12
    gone = await api_client.get(f"{BASE}/loans/{2**31 - 1}/schedule")
    assert await _refusal(gone) == (404, None, "credit.err_loan_gone")


async def test_a_loan_without_a_start_starts_today(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-012"""
    created = await api_client.post(f"{BASE}/loans", json={"name": "Raty", "principal": "600"})
    assert created.status_code == 201, created.text
    loan = created.json()
    assert (loan["start_date"], loan["months_elapsed"], loan["term_months"]) == (
        datetime.date.today().isoformat(),
        0,
        60,
    )
    assert loan["remaining_balance"] == "600.00"


async def test_a_loan_is_refused_at_its_field(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-012"""
    cases: list[tuple[dict[str, Any], str, str]] = [
        ({"name": " ", "principal": "100"}, "name", "credit.err_name_required"),
        ({"name": "Raty", "principal": "0"}, "principal", "credit.err_principal_required"),
        (
            {"name": "Raty", "principal": "100", "term_months": 0},
            "term_months",
            "credit.err_term_range",
        ),
        ({"name": "Raty", "principal": "100", "apr": "101"}, "apr", "credit.err_apr_range"),
    ]
    before = await _account_names(api_client)
    for body, field, key in cases:
        status, got_field, got_key = await _refusal(
            await api_client.post(f"{BASE}/loans", json=body)
        )
        assert (status, got_field) == (422, field), body
        assert got_key == key, body
    assert await _account_names(api_client) == before


async def test_a_failure_half_way_leaves_no_account(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-CRD-011, KAL-CRD-012

    The account is in the session before its card or loan is made; when that fails,
    neither is saved.
    """

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise ValidationError("refused for the test")

    before = await _account_names(api_client)
    monkeypatch.setattr(credit_service, "_card_profile", refuse)
    card = await api_client.post(f"{BASE}/cards", json={"name": "Karta", "credit_limit": "10"})
    assert card.status_code == 422
    monkeypatch.setattr(credit_service, "compute_monthly_payment", refuse)
    loan = await api_client.post(f"{BASE}/loans", json={"name": "Kredyt", "principal": "10"})
    assert loan.status_code == 422
    assert await _account_names(api_client) == before


async def test_the_cards_and_loans_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-CRD-013"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    card = (
        await http.post(
            f"{BASE}/cards", json={"name": "Ich karta", "credit_limit": "100"}, headers=theirs
        )
    ).json()
    loan = (
        await http.post(
            f"{BASE}/loans", json={"name": "Ich kredyt", "principal": "100"}, headers=theirs
        )
    ).json()
    free = (
        await http.post(
            "/api/v1/accounts/",
            json={"name": "Ich konto", "type": "credit", "balance": "0"},
            headers=theirs,
        )
    ).json()

    moved = await http.patch(f"{BASE}/cards/{card['id']}", json={"apr": "1"}, headers=ours)
    assert moved.status_code == 404
    schedule = await http.get(f"{BASE}/loans/{loan['id']}/schedule", headers=ours)
    assert schedule.status_code == 404
    taken = await http.post(
        f"{BASE}/cards", json={"account_id": free["id"], "credit_limit": "1"}, headers=ours
    )
    assert (taken.status_code, taken.json()["error"]["field"]) == (422, "account_id")
    for path in ("cards", "loans", "accounts"):
        assert (await http.get(f"{BASE}/{path}", headers=ours)).json() == []
    assert len((await http.get(f"{BASE}/cards", headers=theirs)).json()) == 1


ROUTES = [
    ("GET", f"{BASE}/cards"),
    ("POST", f"{BASE}/cards"),
    ("PATCH", f"{BASE}/cards/1"),
    ("GET", f"{BASE}/accounts"),
    ("GET", f"{BASE}/loans"),
    ("POST", f"{BASE}/loans"),
    ("GET", f"{BASE}/loans/1/schedule"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-CRD-013"""
    response = await api_client_unauth.request(method, path, json={})
    assert response.status_code == 401
