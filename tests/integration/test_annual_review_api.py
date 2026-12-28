# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/annual-review``: the year in numbers, the carry, the commitments.

The carry is built on the server from the year and the per-cent changes each
time, so the page holds no plan between the preview and the apply. Amounts are
the literals of KAL-ANR-001 and -002 ("raise Insurance by 10%").

Covers: KAL-ANR-001, KAL-ANR-002, KAL-ANR-003, KAL-ANR-004, KAL-IRR-011
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError
from kaleta.models.account import Account, AccountType
from kaleta.models.irregular_item import IrregularItem
from kaleta.models.reserve_fund import ReserveFund, ReserveFundKind
from kaleta.models.subscription import Subscription, SubscriptionStatus
from kaleta.models.yearly_plan import YearlyPlan
from kaleta.schemas.budget import BudgetCreate
from kaleta.schemas.category import CategoryCreate, CategoryType
from kaleta.services import BudgetService, CategoryService
from kaleta.services.irregular_item_service import IrregularItemService
from tests.integration.browser_sessions import World

BASE = "/api/v1/annual-review"
THIS_YEAR = datetime.date.today().year
YEAR = THIS_YEAR - 1


def _error(response: Any) -> dict[str, Any]:
    error: dict[str, Any] = response.json()["error"]
    return error


async def _category(session: AsyncSession, name: str) -> int:
    created = await CategoryService(session).create(
        CategoryCreate(name=name, type=CategoryType.EXPENSE)
    )
    return created.id


async def _monthly(session: AsyncSession, category_id: int, amount: str, year: int = YEAR) -> None:
    await BudgetService(session).bulk_upsert(
        [
            BudgetCreate(category_id=category_id, amount=Decimal(amount), month=m, year=year)
            for m in range(1, 13)
        ]
    )


async def _next_year_total(session: AsyncSession, category_id: int) -> Decimal:
    session.expire_all()
    return sum(
        (
            b.amount
            for b in await BudgetService(session).list_for_year(YEAR + 1)
            if b.category_id == category_id
        ),
        Decimal("0"),
    )


async def _post(api_client: AsyncClient, path: str, **body: Any) -> Any:
    return await api_client.post(f"{BASE}/{path}", json={"year": YEAR, **body})


async def test_the_summary_serialises_the_differences(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-ANR-001"""
    insurance = await _category(session, "Insurance")
    await _monthly(session, insurance, "100.00")

    response = await api_client.get(f"{BASE}/summary", params={"year": YEAR})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["year"] == YEAR
    assert body["years"] == list(range(THIS_YEAR, THIS_YEAR - 6, -1))
    [row] = body["rows"]
    assert (row["planned"], row["actual"], row["difference"]) == ("1200.00", "0.00", "1200.00")
    assert row["over_plan"] is False
    assert (body["planned_total"], body["difference_total"]) == ("1200.00", "1200.00")


@pytest.mark.parametrize("asked", [None, THIS_YEAR - 6, THIS_YEAR + 1])
async def test_a_year_not_offered_is_the_current_one(
    api_client: AsyncClient, asked: int | None
) -> None:
    """Covers: KAL-ANR-001"""
    params = {} if asked is None else {"year": asked}
    response = await api_client.get(f"{BASE}/summary", params=params)
    assert response.status_code == 200, response.text
    assert response.json()["year"] == THIS_YEAR


async def test_the_carry_moves_a_category_by_its_per_cent(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-ANR-002"""
    insurance = await _category(session, "Insurance")
    food = await _category(session, "Food")
    await _monthly(session, insurance, "100.00")
    await _monthly(session, food, "500.00")
    change = {str(insurance): "10"}

    preview = await _post(api_client, "carry", adjustments=change)
    assert preview.status_code == 200, preview.text
    rows = {r["name"]: r for r in preview.json()["rows"]}
    assert (rows["Insurance"]["pct"], rows["Insurance"]["next_amount"]) == ("10.00", "1320.00")
    assert rows["Food"]["next_amount"] == "6000.00"
    assert preview.json()["replaces_plan"] is False
    assert "payload" not in preview.json()

    diff = await _post(api_client, "carry/diff", adjustments=change)
    assert diff.json()["outcome"] == "changes"
    assert len(diff.json()["added"]) == 24

    applied = await _post(api_client, "carry/apply", adjustments=change)
    assert applied.status_code == 200, applied.text
    assert applied.json() == {"next_year": YEAR + 1, "written": 24}
    assert await _next_year_total(session, insurance) == Decimal("1320.00")
    assert await _next_year_total(session, food) == Decimal("6000.00")
    again = await _post(api_client, "carry/diff", adjustments=change)
    assert again.json()["outcome"] == "nothing_to_change"
    assert (await _post(api_client, "carry")).json()["replaces_plan"] is True


async def test_apply_reads_the_budgets_as_they_are_then(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-ANR-002"""
    insurance = await _category(session, "Insurance")
    await _monthly(session, insurance, "100.00")
    await _post(api_client, "carry/diff")
    # A budget changed between the preview and the apply is carried as it is now.
    await _monthly(session, insurance, "110.00")

    await _post(api_client, "carry/apply")

    assert await _next_year_total(session, insurance) == Decimal("1320.00")


async def test_a_carry_that_fails_half_way_keeps_nothing(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-ANR-002"""
    insurance = await _category(session, "Insurance")
    await _monthly(session, insurance, "100.00")

    async def broken(*_args: Any) -> int:
        raise RuntimeError("the database went away")

    monkeypatch.setattr(BudgetService, "bulk_upsert", broken)
    with pytest.raises(RuntimeError):
        await _post(api_client, "carry/apply")

    session.expire_all()
    assert (await session.execute(select(YearlyPlan))).scalars().all() == []


@pytest.mark.parametrize("pct", ["-100.01", "1000.01", "NaN", "lots"])
async def test_a_change_out_of_range_is_refused_at_its_category(
    api_client: AsyncClient, pct: str
) -> None:
    """Covers: KAL-ANR-002"""
    refused = await _post(api_client, "carry", adjustments={"7": pct})
    assert refused.status_code == 422, refused.text
    assert _error(refused)["field"] == "adjustments.7"


async def test_a_change_is_rounded_to_a_hundredth(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-ANR-002"""
    insurance = await _category(session, "Insurance")
    await _monthly(session, insurance, "100.00")
    preview = await _post(api_client, "carry", adjustments={str(insurance): "-100"})
    [row] = preview.json()["rows"]
    assert (row["pct"], row["next_amount"]) == ("-100.00", "0.00")
    rounded = await _post(api_client, "carry", adjustments={str(insurance): "10.005"})
    assert rounded.json()["rows"][0]["pct"] == "10.01"


@pytest.mark.parametrize("path", ["carry", "carry/diff", "carry/apply"])
async def test_a_year_the_review_does_not_offer_is_refused(
    api_client: AsyncClient, path: str
) -> None:
    """Covers: KAL-ANR-002"""
    refused = await api_client.post(f"{BASE}/{path}", json={"year": THIS_YEAR - 6})
    assert refused.status_code == 422, refused.text
    assert (_error(refused)["field"], _error(refused)["message_key"]) == (
        "year",
        "errors.annual_review.year_outside",
    )


async def _commitments(api_client: AsyncClient) -> list[dict[str, Any]]:
    response = await api_client.get(f"{BASE}/commitments")
    assert response.status_code == 200, response.text
    body: list[dict[str, Any]] = response.json()
    return body


async def _fund_with_item(session: AsyncSession, **item: Any) -> IrregularItem:
    account = Account(name="Konto", type=AccountType.SAVINGS, opening_balance=Decimal("0"))
    session.add(account)
    await session.flush()
    fund = ReserveFund(
        name="Nieregularne",
        target_amount=Decimal("0"),
        backing_account_id=account.id,
        kind=ReserveFundKind.IRREGULAR,
    )
    session.add(fund)
    await session.flush()
    created = IrregularItem(fund_id=fund.id, **item)
    session.add(created)
    await session.commit()
    return created


async def _subscription(session: AsyncSession, name: str, amount: str) -> Subscription:
    sub = Subscription(
        name=name,
        amount=Decimal(amount),
        cadence_days=365,
        first_seen_at=datetime.date(THIS_YEAR, 1, 10),
    )
    session.add(sub)
    await session.commit()
    return sub


async def test_adjusting_a_subscription_moves_its_item_in_one_write(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-ANR-003, KAL-IRR-011"""
    sub = await _subscription(session, "Cloud backup", "300.00")
    sub_id = sub.id
    item = await _fund_with_item(
        session, name="Cloud backup", yearly_amount=Decimal("300.00"), source_subscription_id=sub_id
    )
    item_id = item.id
    assert [(c["kind"], c["name"]) for c in await _commitments(api_client)] == [
        ("subscription", "Cloud backup")
    ]

    adjusted = await api_client.put(
        f"{BASE}/commitments/subscription/{sub_id}", json={"amount": "360.00"}
    )

    assert adjusted.status_code == 204, adjusted.text
    session.expire_all()
    assert await session.scalar(
        select(Subscription.amount).where(Subscription.id == sub_id)
    ) == Decimal("360.00")
    assert await session.scalar(
        select(IrregularItem.yearly_amount).where(IrregularItem.id == item_id)
    ) == Decimal("360.00")


async def test_adjusting_a_subscription_that_fails_half_way_changes_nothing(
    api_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-ANR-003, KAL-IRR-011 — the charge and its fund item are one write."""
    sub = await _subscription(session, "Cloud archive", "300.00")
    sub_id = sub.id
    item = await _fund_with_item(
        session,
        name="Cloud archive",
        yearly_amount=Decimal("300.00"),
        source_subscription_id=sub_id,
    )
    item_id = item.id
    follow = IrregularItemService.sync_from_subscription

    async def _follow_then_fail(service: IrregularItemService, subscription: Subscription) -> None:
        await follow(service, subscription)
        raise ConflictError("the database went away")

    monkeypatch.setattr(IrregularItemService, "sync_from_subscription", _follow_then_fail)
    refused = await api_client.put(
        f"{BASE}/commitments/subscription/{sub_id}", json={"amount": "360.00"}
    )
    monkeypatch.undo()

    assert refused.status_code == 409
    session.expire_all()
    assert await session.scalar(
        select(Subscription.amount).where(Subscription.id == sub_id)
    ) == Decimal("300.00")
    assert await session.scalar(
        select(IrregularItem.yearly_amount).where(IrregularItem.id == item_id)
    ) == Decimal("300.00")


async def test_adjusting_and_dropping_an_item(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-ANR-003, KAL-ANR-004"""
    item = await _fund_with_item(session, name="Przegląd auta", yearly_amount=Decimal("400.00"))
    path = f"{BASE}/commitments/irregular_item/{item.id}"

    assert (await api_client.put(path, json={"amount": "450"})).status_code == 204
    [row] = await _commitments(api_client)
    assert (row["amount"], row["yearly"]) == ("450.00", "450.00")
    assert (await api_client.delete(path)).status_code == 204
    assert await _commitments(api_client) == []
    gone = await api_client.delete(path)
    assert gone.status_code == 404
    assert _error(gone)["message_key"] == "errors.annual_review.commitment_not_found"


async def test_dropping_a_subscription_cancels_it(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-ANR-004"""
    sub = await _subscription(session, "Gazeta", "120.00")
    sub_id = sub.id

    dropped = await api_client.delete(f"{BASE}/commitments/subscription/{sub_id}")

    assert dropped.status_code == 204, dropped.text
    session.expire_all()
    assert (
        await session.scalar(select(Subscription.status).where(Subscription.id == sub_id))
        is SubscriptionStatus.CANCELLED
    )
    # No longer under review: it cannot be adjusted or dropped here.
    for response in (
        await api_client.put(f"{BASE}/commitments/subscription/{sub_id}", json={"amount": "1"}),
        await api_client.delete(f"{BASE}/commitments/subscription/{sub_id}"),
    ):
        assert response.status_code == 404


@pytest.mark.parametrize(
    ("body", "message_key"),
    [({"amount": "0"}, "errors.field.above"), ({"amount": "-5"}, "errors.field.above")],
)
async def test_an_adjusted_amount_above_zero_is_needed(
    api_client: AsyncClient, session: AsyncSession, body: dict[str, Any], message_key: str
) -> None:
    """Covers: KAL-ANR-003"""
    sub = await _subscription(session, "Gazeta", "120.00")
    refused = await api_client.put(f"{BASE}/commitments/subscription/{sub.id}", json=body)
    assert refused.status_code == 422, refused.text
    assert (_error(refused)["field"], _error(refused)["message_key"]) == ("amount", message_key)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"{BASE}/summary"),
        ("POST", f"{BASE}/carry"),
        ("POST", f"{BASE}/carry/diff"),
        ("POST", f"{BASE}/carry/apply"),
        ("GET", f"{BASE}/commitments"),
        ("PUT", f"{BASE}/commitments/subscription/1"),
        ("DELETE", f"{BASE}/commitments/subscription/1"),
    ],
)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    """Covers: KAL-ANR-001"""
    body = {"year": YEAR, "amount": "1"} if method in ("POST", "PUT") else None
    assert (await api_client_unauth.request(method, path, json=body)).status_code == 401


async def test_the_commitments_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-ANR-003"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    created = await http.post(
        "/api/v1/subscriptions/", json={"name": "Gazeta Nowaków", "amount": "12.00"}, headers=theirs
    )
    sub_id = created.json()["id"]

    assert (await http.get(f"{BASE}/commitments", headers=ours)).json() == []
    path = f"{BASE}/commitments/subscription/{sub_id}"
    assert (await http.put(path, json={"amount": "1"}, headers=ours)).status_code == 404
    assert (await http.delete(path, headers=ours)).status_code == 404
    [kept] = (await http.get(f"{BASE}/commitments", headers=theirs)).json()
    assert (kept["name"], kept["amount"]) == ("Gazeta Nowaków", "12.00")
