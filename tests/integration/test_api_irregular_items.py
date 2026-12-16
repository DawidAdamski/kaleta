# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/reserve-funds/{fund_id}/items`` and ``/plan`` — the irregular fund's items.

Covers: KAL-API-011, KAL-IRR-007, KAL-IRR-011

Names and amounts are the literals of KAL-API-011.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.models.account import AccountType
from kaleta.models.subscription import Subscription
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.gift import GiftCellSet, GiftName
from kaleta.schemas.reserve_fund import ReserveFundCreate, ReserveFundKind
from kaleta.services import AccountService, GiftService, ReserveFundService

BASE = "/api/v1/reserve-funds"


async def _fund(
    session: AsyncSession,
    *,
    name: str = "Wydatki nieregularne",
    kind: ReserveFundKind = ReserveFundKind.IRREGULAR,
) -> int:
    account = await AccountService(session).create(
        AccountCreate(name=f"Konto {name}", type=AccountType.SAVINGS, balance=Decimal("0.00"))
    )
    fund = await ReserveFundService(session).create(
        ReserveFundCreate(
            name=name,
            kind=kind,
            target_amount=Decimal("3000.00"),
            backing_account_id=account.id,
        )
    )
    await session.commit()
    return fund.id


async def _gift(session: AsyncSession, amount: str) -> None:
    gifts = GiftService(session)
    person = await gifts.add_person(GiftName(name="Mama"))
    occasion = await gifts.add_occasion(GiftName(name="Urodziny"))
    await gifts.set_cell(
        datetime.date.today().year, person.id, occasion.id, GiftCellSet(amount=Decimal(amount))
    )
    await session.commit()


async def test_irregular_items_round_trip(api_client: AsyncClient, session: AsyncSession) -> None:
    """Create → list → plan (with the gifts line) → update → delete.

    Covers: KAL-API-011
    """
    fund_id = await _fund(session)
    items = f"{BASE}/{fund_id}/items"

    car = await api_client.post(
        items, json={"name": "Ubezpieczenie auta", "yearly_amount": "1200.00", "due_month": 3}
    )
    assert car.status_code == 201, car.text
    assert car.json()["monthly_contribution"] == "120.00"
    assert car.json()["fund_id"] == fund_id
    car_id = car.json()["id"]

    tax = await api_client.post(
        items, json={"name": "Podatek od nieruchomości", "yearly_amount": "600.00"}
    )
    assert tax.status_code == 201
    tax_id = tax.json()["id"]

    listed = await api_client.get(items)
    assert listed.status_code == 200
    assert [i["name"] for i in listed.json()] == ["Ubezpieczenie auta", "Podatek od nieruchomości"]

    await _gift(session, "300.00")
    plan = await api_client.get(f"{BASE}/{fund_id}/plan")
    assert plan.status_code == 200, plan.text
    body = plan.json()
    assert [d["source"] for d in body["derived_items"]] == ["gifts"]
    assert body["monthly_total"] == "210.00"
    assert body["fund_name"] == "Wydatki nieregularne"
    # KAL-IRR-007: the same rows, grouped; the fields above are unchanged.
    assert {g["key"]: g["yearly_total"] for g in body["groups"]} == {
        "other": "1800.00",
        "derived:gifts": "300.00",
    }
    assert [g["key"] for g in body["groups"]] == ["other", "derived:gifts"]
    assert body["groups"][0]["item_ids"] == [car_id, tax_id]
    assert body["groups"][0]["monthly_total"] == "180.00"

    updated = await api_client.put(f"{items}/{car_id}", json={"yearly_amount": "1500.00"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["monthly_contribution"] == "150.00"
    assert updated.json()["name"] == "Ubezpieczenie auta"

    deleted = await api_client.delete(f"{items}/{tax_id}")
    assert deleted.status_code == 204
    assert [i["id"] for i in (await api_client.get(items)).json()] == [car_id]


async def test_item_through_another_fund_is_404(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """An item addressed through a fund it does not belong to is not found, and unchanged.

    Covers: KAL-API-011
    """
    fund_id = await _fund(session)
    other_id = await _fund(session, name="Drugi fundusz")
    car = await api_client.post(
        f"{BASE}/{fund_id}/items", json={"name": "Ubezpieczenie auta", "yearly_amount": "1200.00"}
    )
    car_id = car.json()["id"]

    wrong = f"{BASE}/{other_id}/items/{car_id}"
    put = await api_client.put(wrong, json={"yearly_amount": "1.00"})
    delete = await api_client.delete(wrong)
    assert [put.status_code, delete.status_code] == [404, 404]
    assert put.json()["error"]["code"] == "not_found"

    still = (await api_client.get(f"{BASE}/{fund_id}/items")).json()
    assert [(i["id"], i["yearly_amount"]) for i in still] == [(car_id, "1200.00")]


async def test_unknown_fund_is_404(api_client: AsyncClient) -> None:
    """Every items route on a fund that does not exist is 404.

    Covers: KAL-API-011
    """
    missing = f"{BASE}/999999"
    responses = [
        await api_client.get(f"{missing}/items"),
        await api_client.get(f"{missing}/plan"),
        await api_client.post(f"{missing}/items", json={"name": "x", "yearly_amount": "1.00"}),
        await api_client.put(f"{missing}/items/1", json={"name": "y"}),
        await api_client.delete(f"{missing}/items/1"),
    ]
    assert [r.status_code for r in responses] == [404] * 5


async def test_emergency_fund_items_are_422(api_client: AsyncClient, session: AsyncSession) -> None:
    """Only an irregular-expenses fund has items.

    Covers: KAL-API-011
    """
    fund_id = await _fund(session, name="Poduszka", kind=ReserveFundKind.EMERGENCY)
    responses = [
        await api_client.get(f"{BASE}/{fund_id}/items"),
        await api_client.get(f"{BASE}/{fund_id}/plan"),
        await api_client.post(
            f"{BASE}/{fund_id}/items", json={"name": "x", "yearly_amount": "1.00"}
        ),
    ]
    assert [r.status_code for r in responses] == [422] * 3
    assert all(r.json()["error"]["code"] == "validation_error" for r in responses)


async def _yearly_subscription(session: AsyncSession, name: str) -> int:
    sub = Subscription(
        name=name,
        amount=Decimal("300.00"),
        cadence_days=365,
        next_expected_at=datetime.date.today() + datetime.timedelta(days=60),
    )
    session.add(sub)
    await session.commit()
    return sub.id


async def test_suggestions_accept_and_dismiss(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """GET suggestions, accept (201, then 200 again), dismiss (204, twice), then 404.

    Covers: KAL-IRR-011
    """
    fund_id = await _fund(session)
    backup = await _yearly_subscription(session, "Kopia w chmurze")
    domain = await _yearly_subscription(session, "Domena")
    base = f"{BASE}/{fund_id}/suggestions"

    listed = await api_client.get(base)
    assert listed.status_code == 200, listed.text
    assert {(s["source_kind"], s["source_id"]) for s in listed.json()} == {
        ("subscription", backup),
        ("subscription", domain),
    }

    body = {"source_kind": "subscription", "source_id": backup}
    accepted = await api_client.post(f"{base}/accept", json=body)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["source_subscription_id"] == backup
    assert accepted.json()["yearly_amount"] == "300.00"
    again = await api_client.post(f"{base}/accept", json=body)
    assert again.status_code == 200
    assert again.json()["id"] == accepted.json()["id"]

    dismiss = {"source_kind": "subscription", "source_id": domain}
    assert (await api_client.post(f"{base}/dismiss", json=dismiss)).status_code == 204
    assert (await api_client.post(f"{base}/dismiss", json=dismiss)).status_code == 204
    assert (await api_client.get(base)).json() == []
    gone = await api_client.post(f"{base}/accept", json=dismiss)
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == "not_found"


async def test_put_links_and_unlinks_a_source(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-IRR-011"""
    fund_id = await _fund(session)
    sub_id = await _yearly_subscription(session, "Kopia w chmurze")
    items = f"{BASE}/{fund_id}/items"
    first = (await api_client.post(items, json={"name": "Kopia", "yearly_amount": "300.00"})).json()
    second = (
        await api_client.post(items, json={"name": "Kopia 2", "yearly_amount": "300.00"})
    ).json()

    linked = await api_client.put(f"{items}/{first['id']}", json={"source_subscription_id": sub_id})
    assert linked.status_code == 200, linked.text
    assert linked.json()["source_subscription_id"] == sub_id

    taken = await api_client.put(f"{items}/{second['id']}", json={"source_subscription_id": sub_id})
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "conflict"

    unlinked = await api_client.put(f"{items}/{first['id']}", json={"source_subscription_id": None})
    assert unlinked.status_code == 200
    assert unlinked.json()["source_subscription_id"] is None
    relinked = await api_client.put(
        f"{items}/{second['id']}", json={"source_subscription_id": sub_id}
    )
    assert relinked.status_code == 200
