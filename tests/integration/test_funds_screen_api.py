# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the funds pages (SPA) ask of ``/api/v1/reserve-funds``.

The funds page reads every card in one answer (``/board``); an irregular fund's
page reads its plan, history and folded groups, records and links payments,
plans the monthly transfer and links a suggestion. Names and figures are
invented; the scenario literals where a scenario gives them.

Covers: KAL-FND-001, KAL-GOL-003, KAL-GOL-004, KAL-RSV-001, KAL-IRR-003, KAL-IRR-004,
KAL-IRR-005, KAL-IRR-006, KAL-IRR-007, KAL-IRR-011, KAL-IRR-012
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError
from kaleta.models.planned_transaction import PlannedTransaction, RecurrenceFrequency
from kaleta.models.subscription import Subscription
from kaleta.models.transaction import TransactionType
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services.transaction_service import TransactionService
from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category

BASE = "/api/v1/reserve-funds"
TODAY = datetime.date.today()


def _error(response: Response) -> dict[str, Any]:
    error: dict[str, Any] = response.json()["error"]
    return error


async def _account(client: AsyncClient, name: str, balance: str = "0.00") -> int:
    return int((await create_account(client, name=name, balance=balance))["id"])


async def _fund(client: AsyncClient, account_id: int, **fields: Any) -> dict[str, Any]:
    body = {
        "name": "Fundusz",
        "kind": "emergency",
        "target_amount": "3000.00",
        "backing_account_id": account_id,
        **fields,
    }
    response = await client.post(f"{BASE}/", json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


async def _irregular(client: AsyncClient, name: str = "Wydatki nieregularne") -> tuple[int, int]:
    account_id = await _account(client, f"Konto {name}")
    fund = await _fund(client, account_id, name=name, kind="irregular", target_amount="0.00")
    return int(fund["id"]), account_id


async def _item(client: AsyncClient, fund_id: int, name: str, yearly: str, **fields: Any) -> int:
    response = await client.post(
        f"{BASE}/{fund_id}/items", json={"name": name, "yearly_amount": yearly, **fields}
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def _expense(client: AsyncClient, name: str) -> int:
    return int((await create_category(client, name=name, type="expense"))["id"])


# ── The funds page ───────────────────────────────────────────────────────────


async def test_the_board_reads_every_card(api_client: AsyncClient) -> None:
    """An emergency fund of 1500.00 against 3000.00, a goal, and an archived fund.

    Covers: KAL-FND-001, KAL-RSV-001
    """
    cash = await _account(api_client, "Gotówka w domu", "1500.00")
    emergency = await _fund(api_client, cash, name="Poduszka", emergency_multiplier=3)
    old_account = await _account(api_client, "Stare konto")
    old = await _fund(api_client, old_account, name="Stary fundusz", kind="irregular")
    assert (await api_client.post(f"{BASE}/{old['id']}/archive")).status_code == 200

    response = await api_client.get(f"{BASE}/board")
    assert response.status_code == 200, response.text
    board = response.json()
    [card] = [f for f in board["funds"] if f["id"] == emergency["id"]]
    assert (card["current_balance"], card["target_amount"]) == ("1500.00", "3000.00")
    assert (card["percent"], card["status"]) == (50, "warning")
    assert card["backing_account_name"] == "Gotówka w domu"
    assert card["currency"] == "PLN"
    assert card["survival_months"] == "1.5"
    assert card["month_ticks"] == [33, 67]
    assert card["reservoir"] == {"state": "partial", "percent": 50, "fill": "0.50", "width": "1"}
    assert [f["name"] for f in board["archived"]] == ["Stary fundusz"]
    assert [t["months"] for t in board["spending_targets"]] == list(range(1, 25))


async def test_a_goal_card_says_its_pace_and_where_its_money_goes_back(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-GOL-003, KAL-GOL-004"""
    main = await _account(api_client, "PKO Main", "1000.00")
    vault = await _account(api_client, "Konto wakacyjne")
    by = (TODAY + datetime.timedelta(days=400)).isoformat()
    goal = await _fund(
        api_client,
        vault,
        name="Holidays 2027",
        kind="vacation",
        target_amount="6000.00",
        target_date=by,
    )
    contributed = await api_client.post(
        f"{BASE}/{goal['id']}/contribute",
        json={"amount": "500.00", "from_account_id": main, "description": "Wpłata"},
    )
    assert contributed.status_code == 200, contributed.text

    board = (await api_client.get(f"{BASE}/board", params={"show": "goals"})).json()
    assert {f["kind"] for f in board["funds"] + board["archived"]} == {"vacation"}
    [card] = [f for f in board["funds"] if f["id"] == goal["id"]]
    assert (card["current_balance"], card["percent"], card["status"]) == ("500.00", 8, "bad")
    assert card["goal_state"] == "pace"
    assert card["release_account_id"] == main
    assert card["survival_months"] is None
    assert card["month_ticks"] == []


async def test_a_goal_dated_by_the_server_when_none_is_given(api_client: AsyncClient) -> None:
    """Covers: KAL-GOL-004 — the contribution and the release carry today's date."""
    main = await _account(api_client, "PKO Main", "6000.00")
    vault = await _account(api_client, "Konto wakacyjne")
    goal = await _fund(api_client, vault, name="Holidays", kind="vacation")
    await api_client.post(
        f"{BASE}/{goal['id']}/contribute", json={"amount": "6000.00", "from_account_id": main}
    )
    closed = await api_client.post(
        f"{BASE}/{goal['id']}/close", json={"release_to_account_id": main}
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["is_archived"] is True
    ledger = await api_client.get("/api/v1/transactions/", params={"account_ids": [vault]})
    assert {row["date"] for row in ledger.json()["items"]} == {TODAY.isoformat()}


async def test_closing_a_goal_that_fails_half_way_changes_nothing(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-GOL-004 — the release and the archiving are one write."""
    main = await _account(api_client, "PKO Main", "500.00")
    vault = await _account(api_client, "Konto wakacyjne")
    goal = await _fund(api_client, vault, name="Holidays", kind="vacation")
    await api_client.post(
        f"{BASE}/{goal['id']}/contribute", json={"amount": "500.00", "from_account_id": main}
    )

    async def _gone(_service: TransactionService, _transaction_id: int) -> None:
        raise ConflictError("the database went away")

    monkeypatch.setattr(TransactionService, "get", _gone)
    refused = await api_client.post(
        f"{BASE}/{goal['id']}/close", json={"release_to_account_id": main}
    )
    monkeypatch.undo()

    assert refused.status_code == 409
    again = (await api_client.get(f"{BASE}/{goal['id']}")).json()
    assert (again["is_archived"], again["current_balance"]) == (False, "500.00")


async def test_the_monthly_contribution_of_a_typed_amount(api_client: AsyncClient) -> None:
    """Covers: KAL-IRR-001 — the tenth rule for an amount not saved yet."""
    path = f"{BASE}/monthly-contribution"
    preview = await api_client.get(path, params={"yearly_amount": "1200"})
    assert preview.status_code == 200, preview.text
    assert preview.json() == {"yearly_amount": "1200.00", "monthly_contribution": "120.00"}
    rounded = await api_client.get(path, params={"yearly_amount": "1234.565"})
    assert rounded.json() == {"yearly_amount": "1234.57", "monthly_contribution": "123.46"}
    for refused in ("0", "-5", "abc", "99999999999999"):
        assert (await api_client.get(path, params={"yearly_amount": refused})).status_code == 422


# ── An irregular fund's page ─────────────────────────────────────────────────


async def test_the_plan_says_what_the_page_shows(api_client: AsyncClient) -> None:
    """Due soon, the funding proposal's state and default start, the group names.

    Covers: KAL-IRR-003, KAL-IRR-007
    """
    fund_id, account_id = await _irregular(api_client)
    plan = (await api_client.get(f"{BASE}/{fund_id}/plan")).json()
    assert plan["funding"]["state"] == "needs_items"
    first = (TODAY.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    assert plan["funding"]["start_date"] == first.isoformat()
    assert plan["is_archived"] is False
    assert plan["backing_account_name"] == "Konto Wydatki nieregularne"

    await _item(api_client, fund_id, "OC auta", "1200.00", due_month=TODAY.month)
    later = (TODAY.month + 5) % 12 + 1
    await _item(api_client, fund_id, "Podatek", "600.00", due_month=later)
    plan = (await api_client.get(f"{BASE}/{fund_id}/plan")).json()
    assert {i["name"]: i["due_soon"] for i in plan["items"]} == {"OC auta": True, "Podatek": False}
    assert [g["label_key"] for g in plan["groups"]] == ["irregular_fund.group_other"]
    assert plan["funding"]["state"] == "needs_source"
    assert account_id == plan["backing_account_id"]
    await _account(api_client, "Konto główne")
    plan = (await api_client.get(f"{BASE}/{fund_id}/plan")).json()
    assert plan["funding"]["state"] == "ready"


async def test_the_planned_transfer_reaches_the_funds_account(api_client: AsyncClient) -> None:
    """The transfer names the fund's account, so posting it feeds the fund.

    It did not: planned with no target account, a posted occurrence wrote only
    the outgoing leg and the fund's balance stayed at zero.

    Covers: KAL-IRR-003, KAL-IRR-006
    """
    fund_id, account_id = await _irregular(api_client)
    source = await _account(api_client, "Konto główne", "5000.00")
    await _item(api_client, fund_id, "Car insurance", "1200.00")
    await _item(api_client, fund_id, "Property tax", "600.00")
    start = (TODAY - datetime.timedelta(days=1)).isoformat()

    planned = await api_client.post(
        f"{BASE}/{fund_id}/funding", json={"from_account_id": source, "start_date": start}
    )
    assert planned.status_code == 201, planned.text
    assert planned.json()["amount"] == "180.00"
    assert planned.json()["refreshed"] is False
    plan_id = planned.json()["planned_transaction_id"]
    row = (await api_client.get(f"/api/v1/planned-transactions/{plan_id}")).json()
    assert (row["account_id"], row["target_account_id"]) == (source, account_id)

    posted = await api_client.post(
        f"/api/v1/planned-transactions/{plan_id}/post-due", params={"lookback_days": 3}
    )
    assert posted.status_code == 200, posted.text
    plan = (await api_client.get(f"{BASE}/{fund_id}/plan")).json()
    assert plan["balance"] == "180.00"

    same = await api_client.post(f"{BASE}/{fund_id}/funding", json={"from_account_id": source})
    assert same.status_code == 409
    await _item(api_client, fund_id, "Car service", "600.00")
    raised = await api_client.post(f"{BASE}/{fund_id}/funding", json={"from_account_id": source})
    assert raised.status_code == 200, raised.text
    assert raised.json() == {
        "planned_transaction_id": plan_id,
        "amount": "240.00",
        "refreshed": True,
    }


async def test_a_transfer_planned_before_the_fix_gets_its_target(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """One found by its description is refreshed in place, never planned twice.

    Covers: KAL-IRR-006
    """
    fund_id, account_id = await _irregular(api_client)
    source = await _account(api_client, "Konto główne")
    await _item(api_client, fund_id, "Car insurance", "1800.00")
    old = PlannedTransaction(
        name="Wydatki nieregularne",
        amount=Decimal("180.00"),
        type=TransactionType.TRANSFER,
        account_id=source,
        description="Konto główne → Konto Wydatki nieregularne",
        frequency=RecurrenceFrequency.MONTHLY,
        interval=1,
        start_date=TODAY,
        is_active=True,
    )
    session.add(old)
    await session.commit()

    response = await api_client.post(f"{BASE}/{fund_id}/funding", json={"from_account_id": source})
    assert response.status_code == 200, response.text
    assert response.json()["planned_transaction_id"] == old.id
    row = (await api_client.get(f"/api/v1/planned-transactions/{old.id}")).json()
    assert row["target_account_id"] == account_id
    transfers = [
        p
        for p in (await api_client.get("/api/v1/planned-transactions/")).json()
        if p["account_id"] == source
    ]
    assert len(transfers) == 1


async def test_funding_refusals_stand_at_the_field(api_client: AsyncClient) -> None:
    """Covers: KAL-IRR-003"""
    fund_id, account_id = await _irregular(api_client)
    await _item(api_client, fund_id, "Car insurance", "1200.00")
    itself = await api_client.post(
        f"{BASE}/{fund_id}/funding", json={"from_account_id": account_id}
    )
    assert itself.status_code == 422
    assert _error(itself)["field"] == "from_account_id"
    assert _error(itself)["message_key"] == "errors.irregular_item.source_must_differ"
    missing = await api_client.post(
        f"{BASE}/{fund_id}/funding", json={"from_account_id": 2_000_000_000}
    )
    assert missing.status_code == 404
    assert _error(missing)["field"] == "from_account_id"


async def test_payments_are_recorded_and_linked(api_client: AsyncClient) -> None:
    """Covers: KAL-IRR-004, KAL-IRR-005"""
    fund_id, _ = await _irregular(api_client)
    insurance = await _expense(api_client, "Ubezpieczenia")
    heating = await _expense(api_client, "Ogrzewanie")
    car = await _item(api_client, fund_id, "Car insurance", "1200.00", category_id=insurance)
    payments = f"{BASE}/{fund_id}/payments"

    paid = await api_client.post(
        payments, json={"item_id": car, "amount": "1250.00", "date": "2026-03-02"}
    )
    assert paid.status_code == 201, paid.text
    entry = paid.json()
    assert (entry["kind"], entry["amount"], entry["item_name"]) == (
        "payment",
        "-1250.00",
        "Car insurance",
    )
    assert entry["description"] == "Car insurance"

    unplanned = await api_client.post(
        payments,
        json={
            "amount": "300.00",
            "date": "2026-03-03",
            "description": "heating underpayment",
            "category_id": heating,
        },
    )
    assert unplanned.status_code == 201, unplanned.text
    assert unplanned.json()["kind"] == "unplanned"

    linked = await api_client.put(
        f"{payments}/{unplanned.json()['transaction_id']}", json={"item_id": car}
    )
    assert linked.status_code == 200, linked.text
    assert (linked.json()["kind"], linked.json()["item_id"]) == ("payment", car)
    cleared = await api_client.put(f"{payments}/{entry['transaction_id']}", json={"item_id": None})
    assert cleared.json()["kind"] == "unplanned"

    history = (await api_client.get(f"{BASE}/{fund_id}/history")).json()
    assert [e["description"] for e in history["entries"]] == [
        "heating underpayment",
        "Car insurance",
    ]
    assert (history["limit"], history["has_more"]) == (100, False)
    plan = (await api_client.get(f"{BASE}/{fund_id}/plan")).json()
    assert plan["balance"] == "-1550.00"


async def test_a_payment_refused_at_its_field(api_client: AsyncClient) -> None:
    """Covers: KAL-IRR-005, KAL-ERR-003"""
    fund_id, _ = await _irregular(api_client)
    payments = f"{BASE}/{fund_id}/payments"
    no_category = await api_client.post(payments, json={"amount": "300.00", "date": "2026-03-03"})
    assert no_category.status_code == 422
    assert _error(no_category)["field"] == "category_id"
    assert _error(no_category)["message_key"] == "errors.irregular_item.payment_needs_category"
    heating = await _expense(api_client, "Ogrzewanie")
    no_date = await api_client.post(
        payments, json={"amount": "300.00", "date": "", "category_id": heating}
    )
    assert no_date.status_code == 422
    assert _error(no_date)["field"] == "date"
    three_places = await api_client.post(
        payments, json={"amount": "3.001", "date": "2026-03-03", "category_id": heating}
    )
    assert three_places.status_code == 422
    history = (await api_client.get(f"{BASE}/{fund_id}/history")).json()
    assert history["entries"] == []


async def test_a_payment_that_fails_half_way_leaves_nothing(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-IRR-004 — the expense and its link to the item are one write."""
    fund_id, _ = await _irregular(api_client)
    insurance = await _expense(api_client, "Ubezpieczenia")
    car = await _item(api_client, fund_id, "Car insurance", "1200.00", category_id=insurance)

    async def _gone(_service: TransactionService, _transaction_id: int) -> None:
        raise ConflictError("the database went away")

    monkeypatch.setattr(TransactionService, "get", _gone)
    refused = await api_client.post(
        f"{BASE}/{fund_id}/payments",
        json={"item_id": car, "amount": "1250.00", "date": "2026-03-02"},
    )
    monkeypatch.undo()

    assert refused.status_code == 409
    assert (await api_client.get(f"{BASE}/{fund_id}/history")).json()["entries"] == []


async def test_the_history_says_when_it_leaves_older_rows_out(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-005"""
    fund_id, account_id = await _irregular(api_client)
    salary = int((await create_category(api_client, name="Wpłaty", type="income"))["id"])
    rows = [
        TransactionCreate(
            account_id=account_id,
            category_id=salary,
            amount=Decimal("1.00"),
            type=TransactionType.INCOME,
            date=datetime.date(2025, 1, 1) + datetime.timedelta(days=day),
            description=f"Wpłata {day}",
        )
        for day in range(101)
    ]
    await TransactionService(session).create_bulk(rows)

    history = (await api_client.get(f"{BASE}/{fund_id}/history")).json()
    assert (len(history["entries"]), history["limit"], history["has_more"]) == (100, 100, True)
    assert history["entries"][0]["description"] == "Wpłata 100"


async def test_a_suggestion_links_to_an_item_without_a_source(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-011"""
    fund_id, _ = await _irregular(api_client)
    backup = Subscription(
        name="Cloud backup",
        amount=Decimal("300.00"),
        cadence_days=365,
        next_expected_at=TODAY + datetime.timedelta(days=60),
    )
    session.add(backup)
    await session.commit()
    item = await _item(api_client, fund_id, "Kopia", "300.00")
    link = f"{BASE}/{fund_id}/suggestions/link"
    body = {"source_kind": "subscription", "source_id": backup.id, "item_id": item}

    linked = await api_client.post(link, json=body)
    assert linked.status_code == 200, linked.text
    assert linked.json()["source_subscription_id"] == backup.id
    again = await api_client.post(link, json=body)
    assert again.status_code == 409
    assert _error(again)["field"] == "item_id"
    assert _error(again)["message_key"] == "errors.irregular_item.item_already_linked"


async def test_an_archived_fund_is_read_only(api_client: AsyncClient) -> None:
    """Covers: KAL-IRR-012"""
    fund_id, _ = await _irregular(api_client)
    heating = await _expense(api_client, "Ogrzewanie")
    item = await _item(api_client, fund_id, "Dentysta", "600.00")
    assert (await api_client.post(f"{BASE}/{fund_id}/archive")).status_code == 200

    plan = await api_client.get(f"{BASE}/{fund_id}/plan")
    assert plan.status_code == 200
    assert plan.json()["is_archived"] is True
    assert (await api_client.get(f"{BASE}/{fund_id}/history")).status_code == 200
    for response in (
        await api_client.post(
            f"{BASE}/{fund_id}/items", json={"name": "Nowy", "yearly_amount": "100.00"}
        ),
        await api_client.put(f"{BASE}/{fund_id}/items/{item}", json={"name": "Inny"}),
        await api_client.delete(f"{BASE}/{fund_id}/items/{item}"),
        await api_client.post(
            f"{BASE}/{fund_id}/payments",
            json={"amount": "1.00", "date": "2026-03-03", "category_id": heating},
        ),
        await api_client.post(f"{BASE}/{fund_id}/funding", json={"from_account_id": 1}),
    ):
        assert response.status_code == 422, response.text
        assert _error(response)["message_key"] == "errors.irregular_item.fund_archived"
    [kept] = (await api_client.get(f"{BASE}/{fund_id}/items")).json()
    assert kept["name"] == "Dentysta"


# ── Folded groups, who may ───────────────────────────────────────────────────


async def test_folded_groups_are_kept_for_the_browser(world: World) -> None:
    """Covers: KAL-IRR-007"""
    laptop = world.new_browser()
    await laptop.sign_in(world.kowalscy)
    proof = await laptop.proof()
    account = await laptop.http.post(
        "/api/v1/accounts/",
        json={"name": "Konto funduszu", "type": "savings", "balance": "0", "currency": "PLN"},
        headers=proof,
    )
    fund = await laptop.http.post(
        f"{BASE}/",
        json={
            "name": "Wydatki nieregularne",
            "kind": "irregular",
            "target_amount": "0",
            "backing_account_id": account.json()["id"],
        },
        headers=proof,
    )
    path = f"{BASE}/{fund.json()['id']}/folded-groups"
    assert (await laptop.http.get(path)).json() == {"groups": []}

    saved = await laptop.http.put(
        path, json={"groups": ["other", "category:7", "other"]}, headers=proof
    )
    assert saved.status_code == 204, saved.text
    assert (await laptop.http.get(path)).json() == {"groups": ["category:7", "other"]}
    assert laptop.bucket[f"irregular_collapsed:{fund.json()['id']}"] == ["category:7", "other"]
    too_long = await laptop.http.put(path, json={"groups": ["x" * 65]}, headers=proof)
    assert too_long.status_code == 422
    missing = await laptop.http.get(f"{BASE}/2000000000/folded-groups")
    assert missing.status_code == 404


async def test_folded_groups_are_for_a_browser_only(api_client: AsyncClient) -> None:
    fund_id, _ = await _irregular(api_client)
    assert (await api_client.get(f"{BASE}/{fund_id}/folded-groups")).status_code == 401


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"{BASE}/board"),
        ("GET", f"{BASE}/monthly-contribution?yearly_amount=10"),
        ("GET", f"{BASE}/1/history"),
        ("POST", f"{BASE}/1/payments"),
        ("PUT", f"{BASE}/1/payments/1"),
        ("POST", f"{BASE}/1/funding"),
        ("POST", f"{BASE}/1/suggestions/link"),
    ],
)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    assert (await api_client_unauth.request(method, path, json={})).status_code == 401


async def test_funds_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-IRR-004"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    account = await http.post(
        "/api/v1/accounts/",
        json={"name": "Konto Nowaków", "type": "savings", "balance": "0", "currency": "PLN"},
        headers=theirs,
    )
    account_id = account.json()["id"]
    fund = await http.post(
        f"{BASE}/",
        json={
            "name": "Fundusz Nowaków",
            "kind": "irregular",
            "target_amount": "0",
            "backing_account_id": account_id,
        },
        headers=theirs,
    )
    fund_id = fund.json()["id"]
    item = await http.post(
        f"{BASE}/{fund_id}/items", json={"name": "OC", "yearly_amount": "1200.00"}, headers=theirs
    )

    board = (await http.get(f"{BASE}/board", headers=ours)).json()
    assert board["funds"] == [] and board["archived"] == []
    for response in (
        await http.get(f"{BASE}/{fund_id}/history", headers=ours),
        await http.post(
            f"{BASE}/{fund_id}/payments",
            json={"amount": "1.00", "date": "2026-03-03"},
            headers=ours,
        ),
        await http.put(f"{BASE}/{fund_id}/payments/1", json={"item_id": None}, headers=ours),
        await http.post(f"{BASE}/{fund_id}/funding", json={"from_account_id": 1}, headers=ours),
        await http.post(
            f"{BASE}/{fund_id}/suggestions/link",
            json={"source_kind": "subscription", "source_id": 1, "item_id": item.json()["id"]},
            headers=ours,
        ),
    ):
        assert response.status_code == 404, response.text
    plan = (await http.get(f"{BASE}/{fund_id}/plan", headers=theirs)).json()
    assert [i["name"] for i in plan["items"]] == ["OC"]
