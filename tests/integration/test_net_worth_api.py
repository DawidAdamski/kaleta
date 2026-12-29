# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/net-worth/sheet`` and ``/api/v1/assets``: what the Net Worth page reads and writes.

Covers: KAL-NWT-001, KAL-NWT-002, KAL-NWT-004
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_institution

SHEET = "/api/v1/net-worth/sheet"
ASSETS = "/api/v1/assets"


async def _asset(client: AsyncClient, **fields: Any) -> dict[str, Any]:
    body = {"name": "Mieszkanie", "type": "real_estate", "value": "350000.00", **fields}
    response = await client.post(f"{ASSETS}/", json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def test_the_sheet_puts_each_account_on_its_side_largest_first(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-NWT-004

    A liability reads as the amount owed, positive, and the rows of each side
    add up to its total; an overpaid card is money held.
    """
    bank = await create_institution(api_client, name="Bank Przykładowy")
    await create_account(api_client, name="Konto", balance="6000.00", institution_id=bank["id"])
    await create_account(api_client, name="Gotówka", type="cash", balance="200.00")
    await create_account(api_client, name="Karta", type="credit", balance="-2000.00")
    await create_account(api_client, name="Karta nadpłacona", type="credit", balance="25.00")
    await _asset(api_client, name="Samochód", type="vehicle", value="2000.00")

    sheet = (await api_client.get(SHEET)).json()

    assert [(a["name"], a["amount"]) for a in sheet["assets"]] == [
        ("Konto", "6000.00"),
        ("Gotówka", "200.00"),
        ("Karta nadpłacona", "25.00"),
    ]
    assert sheet["assets"][0]["institution_name"] == "Bank Przykładowy"
    [card] = sheet["liabilities"]
    assert (card["name"], card["side"], card["balance"], card["amount"]) == (
        "Karta",
        "liability",
        "-2000.00",
        "2000.00",
    )
    assert card["amount_in_default"] == "2000.00"
    assert card["converted"] is False
    assert Decimal(sheet["account_assets"]) == Decimal("6225.00")
    assert Decimal(sheet["total_physical_assets"]) == Decimal("2000.00")
    assert Decimal(sheet["total_assets"]) == Decimal("8225.00")
    assert Decimal(sheet["total_liabilities"]) == Decimal("2000.00")
    assert Decimal(sheet["net_worth"]) == Decimal("6225.00")
    assert sheet["physical_assets"][0]["name"] == "Samochód"
    assert sheet["split"]["liabilities"] == pytest.approx(2000 / 10225 * 100)
    assert len(sheet["history"]) == 13
    last = sheet["history"][-1]
    assert {"year", "month"} <= last.keys() and "label" not in last
    assert Decimal(last["net_worth"]) == Decimal("6225.00")
    assert sheet["unrated"] == []


async def test_the_sheet_names_what_was_counted_one_to_one(api_client: AsyncClient) -> None:
    """Covers: KAL-NWT-004

    With no rate known for CHF, the account is converted 1:1 and named.
    """
    await create_account(api_client, name="Konto w frankach", currency="CHF", balance="100.00")

    sheet = (await api_client.get(SHEET, params={"default_currency": "PLN"})).json()

    [line] = sheet["assets"]
    assert (line["converted"], line["rate_known"]) == (True, False)
    assert sheet["unrated"] == ["Konto w frankach"]


async def test_a_holding_counted_one_to_one_is_named_too(api_client: AsyncClient) -> None:
    """Covers: KAL-NWT-004 — a holding in a currency with no rate, beside an account."""
    await create_account(api_client, name="Konto w frankach", currency="CHF", balance="100.00")
    holding = await api_client.post(
        "/api/v1/holdings/",
        json={
            "name": "Fundusz w frankach",
            "kind": "etf",
            "currency": "CHF",
            "first_purchase": {
                "purchased_on": "2026-01-15",
                "units": "10",
                "unit_price": "42.00",
            },
        },
    )
    assert holding.status_code == 201, holding.text

    sheet = (await api_client.get(SHEET, params={"default_currency": "PLN"})).json()

    assert sheet["unrated"] == ["Konto w frankach", "Fundusz w frankach"]


async def test_the_sheet_of_nothing_has_no_bar(api_client: AsyncClient) -> None:
    sheet = (await api_client.get(SHEET)).json()
    assert sheet["split"] is None
    assert (sheet["assets"], sheet["liabilities"], sheet["physical_assets"]) == ([], [], [])


@pytest.mark.parametrize("currency", ["pln", "PL", "PLNN", "P1N"])
async def test_the_sheet_refuses_a_currency_that_is_no_code(
    api_client: AsyncClient, currency: str
) -> None:
    response = await api_client.get(SHEET, params={"default_currency": currency})
    assert response.status_code == 422


async def test_a_physical_asset_is_added_changed_and_deleted(api_client: AsyncClient) -> None:
    """Covers: KAL-NWT-001"""
    created = await _asset(api_client, name="  Mieszkanie  ", description=" Kupione w 2019 ")
    assert (created["name"], created["description"], created["value"]) == (
        "Mieszkanie",
        "Kupione w 2019",
        "350000.00",
    )

    changed = await api_client.patch(
        f"{ASSETS}/{created['id']}", json={"value": "360000.004", "name": None}
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()["value"], changed.json()["name"]) == ("360000.00", "Mieszkanie")
    listed = (await api_client.get(SHEET)).json()["physical_assets"]
    assert [(a["name"], a["value"]) for a in listed] == [("Mieszkanie", "360000.00")]

    assert (await api_client.delete(f"{ASSETS}/{created['id']}")).status_code == 204
    assert (await api_client.get(SHEET)).json()["physical_assets"] == []
    assert (await api_client.delete(f"{ASSETS}/{created['id']}")).status_code == 404


@pytest.mark.parametrize(
    ("body", "field", "key"),
    [
        ({"name": "   "}, "name", "errors.field.blank"),
        ({"name": "x" * 101}, "name", "errors.field.too_long"),
        ({"name": "Rower", "value": "-1.00"}, "value", "errors.field.at_least"),
        ({"name": "Rower", "value": "abc"}, "value", "errors.field.number"),
        ({"name": "Rower", "description": "x" * 501}, "description", "errors.field.too_long"),
        ({"name": "Rower", "value": "99999999999999.00"}, "value", "errors.field.amount_too_large"),
    ],
)
async def test_a_physical_asset_is_refused_at_its_field(
    api_client: AsyncClient, body: dict[str, Any], field: str, key: str
) -> None:
    """Covers: KAL-NWT-002"""
    response = await api_client.post(f"{ASSETS}/", json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["field"], error["message_key"]) == (field, key)
    assert (await api_client.get(f"{ASSETS}/")).json() == []


async def test_a_change_is_refused_at_its_field(api_client: AsyncClient) -> None:
    """Covers: KAL-NWT-002"""
    asset = await _asset(api_client)
    response = await api_client.patch(f"{ASSETS}/{asset['id']}", json={"value": "-5"})
    assert response.status_code == 422
    assert response.json()["error"]["field"] == "value"
    response = await api_client.patch(f"{ASSETS}/{asset['id']}", json={"name": ""})
    assert response.json()["error"]["message_key"] == "errors.field.blank"


async def test_an_asset_that_is_not_there_is_not_found(api_client: AsyncClient) -> None:
    for method, path in (
        ("PATCH", f"{ASSETS}/999999"),
        ("DELETE", f"{ASSETS}/999999"),
    ):
        response = await api_client.request(method, path, json={"name": "X"})
        assert response.status_code == 404
        assert response.json()["error"]["message_key"] == "errors.asset.not_found"
    too_large = await api_client.patch(f"{ASSETS}/{2**40}", json={"name": "X"})
    assert too_large.status_code == 422


ROUTES = [
    ("GET", SHEET),
    ("GET", f"{ASSETS}/"),
    ("POST", f"{ASSETS}/"),
    ("PATCH", f"{ASSETS}/1"),
    ("DELETE", f"{ASSETS}/1"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_nobody_gets_in_without_signing_in(
    api_client_unauth: AsyncClient, method: str, path: str
) -> None:
    response = await api_client_unauth.request(method, path, json={})
    assert response.status_code == 401


async def test_the_assets_of_another_family_are_not_there(world: World) -> None:
    """Covers: KAL-NWT-001"""
    http = world.new_browser().http
    for family in (world.kowalscy, world.nowakowie):
        await world.new_browser().sign_in(family)
    ours = {"Authorization": f"Bearer {await world.kowalscy.bearer_token()}"}
    theirs = {"Authorization": f"Bearer {await world.nowakowie.bearer_token()}"}
    body = {"name": "Działka", "type": "real_estate", "value": "80000.00"}
    asset = (await http.post(f"{ASSETS}/", json=body, headers=theirs)).json()

    path = f"{ASSETS}/{asset['id']}"
    assert (await http.patch(path, json={"name": "X"}, headers=ours)).status_code == 404
    assert (await http.delete(path, headers=ours)).status_code == 404
    assert (await http.get(SHEET, headers=ours)).json()["physical_assets"] == []
    still = (await http.get(SHEET, headers=theirs)).json()["physical_assets"]
    assert [(a["name"], a["value"]) for a in still] == [("Działka", "80000.00")]
