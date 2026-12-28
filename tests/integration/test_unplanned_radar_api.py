# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/unplanned-radar``: the radar's read, and planning or dismissing a candidate.

The server detects a candidate again from its key; the client never sends the
charges. Amounts are the literals of KAL-REC-005, -007 and -009.

Covers: KAL-REC-003, KAL-REC-005, KAL-REC-007, KAL-REC-008, KAL-REC-009
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import Account, AccountType
from kaleta.models.category import Category, CategoryType
from kaleta.models.payee import Payee
from kaleta.models.planned_transaction import PlannedTransaction
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.services.planned_transaction_service import PlannedTransactionService
from tests.integration.browser_sessions import World

BASE = "/api/v1/unplanned-radar"
TODAY = datetime.date.today()


def _error(response: Any) -> dict[str, Any]:
    error: dict[str, Any] = response.json()["error"]
    return error


class _History:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def account(self, name: str = "Konto") -> Account:
        account = Account(name=name, type=AccountType.CHECKING, opening_balance=Decimal("0"))
        self.session.add(account)
        await self.session.flush()
        return account

    async def category(self, name: str, kind: CategoryType = CategoryType.EXPENSE) -> Category:
        category = Category(name=name, type=kind)
        self.session.add(category)
        await self.session.flush()
        return category

    async def yearly(
        self,
        name: str,
        amounts: tuple[str, str],
        *,
        account: Account,
        category: Category | None = None,
    ) -> Payee:
        """Two charges to payee ``name``, two years and one year ago."""
        payee = Payee(name=name)
        self.session.add(payee)
        await self.session.flush()
        for days_ago, amount in zip((730, 365), amounts, strict=True):
            self.session.add(
                Transaction(
                    account_id=account.id,
                    category_id=category.id if category is not None else None,
                    payee_id=payee.id,
                    amount=-Decimal(amount),
                    type=TransactionType.EXPENSE,
                    date=TODAY - datetime.timedelta(days=days_ago),
                    description=name,
                )
            )
        await self.session.commit()
        return payee


@pytest.fixture
def history(session: AsyncSession) -> _History:
    return _History(session)


async def _panel(api_client: AsyncClient) -> dict[str, Any]:
    response = await api_client.get(f"{BASE}/")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _candidate(panel: dict[str, Any], name: str) -> dict[str, Any]:
    [found] = [c for c in panel["candidates"] if c["name"] == name]
    return found


async def test_the_radar_lists_candidates_with_their_totals(
    api_client: AsyncClient, history: _History
) -> None:
    """Covers: KAL-REC-005, KAL-REC-009"""
    account = await history.account()
    car = await history.category("Samochód")
    await history.yearly("Serwis Auto", ("1200.00", "1400.00"), account=account, category=car)
    await history.yearly("Kominiarz", ("150.00", "150.00"), account=account, category=car)

    panel = await _panel(api_client)

    serwis = _candidate(panel, "Serwis Auto")
    assert serwis["key"].startswith("payee.")
    assert (serwis["typical_amount"], serwis["occurrences"]) == ("1300.00", 2)
    assert (serwis["frequency"], serwis["interval"]) == ("yearly", 1)
    assert (serwis["account_id"], serwis["category_id"]) == (account.id, car.id)
    assert "transaction_ids" not in serwis
    assert panel["summary"]["candidate_count"] == 2
    assert panel["summary"]["yearly_total"] == "1450.00"
    assert panel["summary"]["monthly_equivalent"] == "145.00"
    assert panel["planned"] == []


async def test_a_category_not_for_expenses_is_not_suggested(
    api_client: AsyncClient, history: _History
) -> None:
    """Covers: KAL-REC-005"""
    account = await history.account()
    refund = await history.category("Zwroty", CategoryType.INCOME)
    await history.yearly("Serwis Auto", ("1300.00", "1300.00"), account=account, category=refund)

    assert _candidate(await _panel(api_client), "Serwis Auto")["category_id"] is None


async def test_planning_a_candidate_links_its_charges(
    api_client: AsyncClient, history: _History, session: AsyncSession
) -> None:
    """Covers: KAL-REC-007, KAL-REC-003"""
    account = await history.account()
    car = await history.category("Samochód")
    await history.yearly("Serwis Auto", ("1200.00", "1400.00"), account=account, category=car)
    key = _candidate(await _panel(api_client), "Serwis Auto")["key"]

    planned = await api_client.post(f"{BASE}/candidates/plan", json={"key": key})

    assert planned.status_code == 201, planned.text
    assert planned.json()["name"] == "Serwis Auto"
    plan = await session.get(PlannedTransaction, planned.json()["planned_transaction_id"])
    assert plan is not None
    assert (plan.amount, plan.account_id, plan.category_id) == (
        Decimal("1300.00"),
        account.id,
        car.id,
    )
    panel = await _panel(api_client)
    assert [c for c in panel["candidates"] if c["name"] == "Serwis Auto"] == []
    [row] = panel["planned"]
    assert (row["name"], row["linked_count"]) == ("Serwis Auto", 2)


async def test_what_the_member_sent_is_used_and_what_was_left_out_is_the_candidates(
    api_client: AsyncClient, history: _History, session: AsyncSession
) -> None:
    """Covers: KAL-REC-007"""
    account = await history.account()
    other = await history.account("Oszczędności")
    car = await history.category("Samochód")
    await history.yearly("Serwis Auto", ("1300.00", "1300.00"), account=account, category=car)
    key = _candidate(await _panel(api_client), "Serwis Auto")["key"]
    start = (TODAY + datetime.timedelta(days=20)).isoformat()

    planned = await api_client.post(
        f"{BASE}/candidates/plan",
        json={
            "key": key,
            "name": "  Serwis  i opony ",
            "amount": "1450.005",
            "start_date": start,
            "account_id": other.id,
            "category_id": None,
        },
    )

    assert planned.status_code == 201, planned.text
    plan = await session.get(PlannedTransaction, planned.json()["planned_transaction_id"])
    assert plan is not None
    assert (plan.name, plan.amount, plan.start_date.isoformat()) == (
        "Serwis i opony",
        Decimal("1450.01"),
        start,
    )
    # Sent as null: no category, not the candidate's.
    assert (plan.account_id, plan.category_id) == (other.id, None)


@pytest.mark.parametrize(
    ("body", "field", "message_key"),
    [
        ({"name": "   "}, "name", "errors.field.blank"),
        ({"name": None}, "name", "errors.field.required"),
        ({"amount": "0"}, "amount", "errors.field.above"),
        ({"account_id": None}, "account_id", "errors.field.choose"),
        ({"start_date": None}, "start_date", "errors.field.required"),
        ({"category_id": 0}, "category_id", "errors.field.at_least"),
    ],
)
async def test_a_refused_plan_names_its_field(
    api_client: AsyncClient,
    history: _History,
    body: dict[str, Any],
    field: str,
    message_key: str,
) -> None:
    """Covers: KAL-REC-007"""
    account = await history.account()
    await history.yearly("Serwis Auto", ("1300.00", "1300.00"), account=account)
    key = _candidate(await _panel(api_client), "Serwis Auto")["key"]

    refused = await api_client.post(f"{BASE}/candidates/plan", json={"key": key, **body})

    assert refused.status_code == 422, refused.text
    assert (_error(refused)["field"], _error(refused)["message_key"]) == (field, message_key)


async def test_a_category_for_income_is_refused_at_its_field(
    api_client: AsyncClient, history: _History, session: AsyncSession
) -> None:
    """Covers: KAL-REC-007"""
    account = await history.account()
    salary = await history.category("Pensja", CategoryType.INCOME)
    await history.yearly("Serwis Auto", ("1300.00", "1300.00"), account=account)
    key = _candidate(await _panel(api_client), "Serwis Auto")["key"]

    refused = await api_client.post(
        f"{BASE}/candidates/plan", json={"key": key, "category_id": salary.id}
    )

    assert refused.status_code == 422, refused.text
    assert _error(refused)["field"] == "category_id"
    assert (await session.execute(select(PlannedTransaction))).scalars().all() == []


async def test_planning_that_fails_half_way_keeps_nothing(
    api_client: AsyncClient,
    history: _History,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Covers: KAL-REC-003"""
    account = await history.account()
    await history.yearly("Serwis Auto", ("1300.00", "1300.00"), account=account)
    key = _candidate(await _panel(api_client), "Serwis Auto")["key"]

    async def broken(*_args: Any) -> None:
        raise RuntimeError("the database went away")

    monkeypatch.setattr(PlannedTransactionService, "link_history", broken)
    with pytest.raises(RuntimeError):
        await api_client.post(f"{BASE}/candidates/plan", json={"key": key})

    session.expire_all()
    assert (await session.execute(select(PlannedTransaction))).scalars().all() == []


async def test_a_dismissed_candidate_is_not_detected_again(
    api_client: AsyncClient, history: _History
) -> None:
    """Covers: KAL-REC-008"""
    account = await history.account()
    await history.yearly("Serwis Auto", ("1300.00", "1300.00"), account=account)
    key = _candidate(await _panel(api_client), "Serwis Auto")["key"]

    dismissed = await api_client.post(f"{BASE}/candidates/dismiss", json={"key": key})

    assert dismissed.status_code == 204, dismissed.text
    assert (await _panel(api_client))["candidates"] == []
    again = await api_client.post(f"{BASE}/candidates/dismiss", json={"key": key})
    assert again.status_code == 404
    assert _error(again)["message_key"] == "errors.unplanned_radar.candidate_gone"


async def test_a_key_that_names_nothing_is_404(api_client: AsyncClient) -> None:
    """Covers: KAL-REC-007"""
    for path in ("plan", "dismiss"):
        response = await api_client.post(f"{BASE}/candidates/{path}", json={"key": "payee.7"})
        assert response.status_code == 404, response.text
        assert _error(response)["message_key"] == "errors.unplanned_radar.candidate_gone"
    extra = await api_client.post(
        f"{BASE}/candidates/plan", json={"key": "payee.7", "transaction_ids": [1, 2]}
    )
    assert extra.status_code == 422


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"{BASE}/"),
        ("POST", f"{BASE}/candidates/plan"),
        ("POST", f"{BASE}/candidates/dismiss"),
    ],
)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-REC-005"""
    body = {"key": "payee.1"} if method == "POST" else None
    assert (await api_client_unauth.request(method, path, json=body)).status_code == 401


async def test_the_candidates_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-REC-005"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    account = (
        await http.post(
            "/api/v1/accounts/", json={"name": "Konto Nowaków", "type": "checking"}, headers=theirs
        )
    ).json()
    payee = (
        await http.post("/api/v1/payees/", json={"name": "Serwis Nowaków"}, headers=theirs)
    ).json()
    category = (
        await http.post(
            "/api/v1/categories/", json={"name": "Auto", "type": "expense"}, headers=theirs
        )
    ).json()
    for days_ago in (730, 365):
        created = await http.post(
            "/api/v1/transactions/",
            json={
                "account_id": account["id"],
                "payee_id": payee["id"],
                "category_id": category["id"],
                "amount": "1300.00",
                "type": "expense",
                "date": (TODAY - datetime.timedelta(days=days_ago)).isoformat(),
            },
            headers=theirs,
        )
        assert created.status_code == 201, created.text
    their_panel = (await http.get(f"{BASE}/", headers=theirs)).json()
    key = _candidate(their_panel, "Serwis Nowaków")["key"]

    assert (await http.get(f"{BASE}/", headers=ours)).json()["candidates"] == []
    for path in ("plan", "dismiss"):
        response = await http.post(f"{BASE}/candidates/{path}", json={"key": key}, headers=ours)
        assert response.status_code == 404
    assert _candidate((await http.get(f"{BASE}/", headers=theirs)).json(), "Serwis Nowaków")
