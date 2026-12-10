# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/holdings`` end to end over HTTP, with the KAL-INV scenario literals."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from httpx import AsyncClient

from tests.integration.conftest import create_account

TODAY = datetime.date.today().isoformat()


async def _v80a(client: AsyncClient) -> dict:
    resp = await client.post(
        "/api/v1/holdings/",
        json={
            "name": "Vanguard LifeStrategy 80",
            "symbol": "V80A",
            "kind": "etf",
            "currency": "PLN",
            "first_purchase": {"purchased_on": TODAY, "units": "10", "unit_price": "420.00"},
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_a_holding_is_added_with_its_cost_basis(api_client: AsyncClient) -> None:
    """Covers: KAL-INV-001"""
    body = await _v80a(api_client)

    assert body["symbol"] == "V80A"
    assert Decimal(body["units"]) == Decimal("10")
    assert Decimal(body["cost_basis"]) == Decimal("4200.00")
    assert len(body["purchases"]) == 1


@pytest.mark.asyncio
async def test_a_new_price_revalues_the_holding(api_client: AsyncClient) -> None:
    """Covers: KAL-INV-002"""
    holding = await _v80a(api_client)

    resp = await api_client.post(
        f"/api/v1/holdings/{holding['id']}/valuations",
        json={"valued_on": TODAY, "unit_price": "450.00"},
    )
    assert resp.status_code == 201, resp.text

    body = (await api_client.get(f"/api/v1/holdings/{holding['id']}")).json()
    assert Decimal(body["value"]) == Decimal("4500.00")
    assert Decimal(body["gain"]) == Decimal("300.00")


@pytest.mark.asyncio
async def test_net_worth_reports_the_investments(api_client: AsyncClient) -> None:
    """Covers: KAL-INV-003"""
    await create_account(api_client, balance="20000.00")
    holding = await _v80a(api_client)
    await api_client.post(
        f"/api/v1/holdings/{holding['id']}/valuations",
        json={"valued_on": TODAY, "unit_price": "450.00"},
    )

    body = (await api_client.get("/api/v1/net-worth/")).json()
    assert Decimal(body["net_worth"]) == Decimal("24500.00")
    assert Decimal(body["total_investments"]) == Decimal("4500.00")


@pytest.mark.asyncio
async def test_a_transfer_is_linked_as_a_contribution(api_client: AsyncClient) -> None:
    """Covers: KAL-INV-004"""
    account = await create_account(api_client, balance="5000.00")
    resp = await api_client.post(
        "/api/v1/transactions/",
        json={
            "account_id": account["id"],
            "amount": "1000.00",
            "type": "transfer",
            "transfer_direction": "out",
            "date": TODAY,
            "description": "Przelew do biura maklerskiego",
        },
    )
    assert resp.status_code == 201, resp.text
    transfer = resp.json()
    assert transfer["investment_contribution"] is False
    holding = await _v80a(api_client)
    purchase_id = holding["purchases"][0]["id"]

    resp = await api_client.put(
        f"/api/v1/holdings/purchases/{purchase_id}/contribution",
        json={"transaction_id": transfer["id"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["transaction_id"] == transfer["id"]

    row = (await api_client.get(f"/api/v1/transactions/{transfer['id']}")).json()
    assert row["investment_contribution"] is True

    resp = await api_client.delete(f"/api/v1/holdings/purchases/{purchase_id}/contribution")
    assert resp.status_code == 200
    assert resp.json()["transaction_id"] is None


@pytest.mark.asyncio
async def test_income_is_refused_as_a_contribution(api_client: AsyncClient) -> None:
    account = await create_account(api_client, balance="0.00")
    category = (
        await api_client.post("/api/v1/categories/", json={"name": "Pensja", "type": "income"})
    ).json()
    income = (
        await api_client.post(
            "/api/v1/transactions/",
            json={
                "account_id": account["id"],
                "category_id": category["id"],
                "amount": "100.00",
                "type": "income",
                "date": TODAY,
                "description": "Wynagrodzenie",
            },
        )
    ).json()
    holding = await _v80a(api_client)

    resp = await api_client.put(
        f"/api/v1/holdings/purchases/{holding['purchases'][0]['id']}/contribution",
        json={"transaction_id": income["id"]},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


@pytest.mark.asyncio
async def test_purchases_update_archive_and_delete(api_client: AsyncClient) -> None:
    """Covers: KAL-INV-008

    10 units at 420.00 plus 5 at 400.00 make a cost basis of 6200.00; the
    added purchase can be corrected and deleted, the holding archived.
    """
    holding = await _v80a(api_client)
    hid = holding["id"]

    resp = await api_client.post(
        f"/api/v1/holdings/{hid}/purchases",
        json={"purchased_on": TODAY, "units": "5", "unit_price": "400.00"},
    )
    assert resp.status_code == 201
    pid = resp.json()["id"]
    body = (await api_client.get(f"/api/v1/holdings/{hid}")).json()
    assert Decimal(body["cost_basis"]) == Decimal("6200.00")

    resp = await api_client.patch(f"/api/v1/holdings/purchases/{pid}", json={"units": "1"})
    assert resp.status_code == 200
    assert Decimal(resp.json()["units"]) == Decimal("1")
    assert (await api_client.delete(f"/api/v1/holdings/purchases/{pid}")).status_code == 204
    body = (await api_client.get(f"/api/v1/holdings/{hid}")).json()
    assert len(body["purchases"]) == 1
    assert Decimal(body["cost_basis"]) == Decimal("4200.00")

    resp = await api_client.patch(f"/api/v1/holdings/{hid}", json={"archived": True})
    assert resp.json()["archived"] is True
    listed = (await api_client.get("/api/v1/holdings/?include_archived=false")).json()
    assert listed == []

    assert (await api_client.delete(f"/api/v1/holdings/{hid}")).status_code == 204
    assert (await api_client.get(f"/api/v1/holdings/{hid}")).status_code == 404
