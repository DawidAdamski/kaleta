# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/salary`` gives the Pay yourself a salary page, and how it refuses.

Covers: KAL-SAL-001, KAL-SAL-002, KAL-SAL-003, KAL-SAL-004, KAL-SAL-005

Amounts are the literals of the KAL-SAL scenarios, over the last four complete months.
"""

from __future__ import annotations

import datetime
from typing import Any

from httpx import AsyncClient

from tests.integration.browser_sessions import World
from tests.integration.conftest import create_account, create_category, transaction_payload

PROPOSAL = "/api/v1/salary/proposal"
PLANS = "/api/v1/salary/plans"
TODAY = datetime.date.today()


def _tenth(months_back: int) -> datetime.date:
    index = TODAY.year * 12 + TODAY.month - 1 - months_back
    return datetime.date(index // 12, index % 12 + 1, 10)


async def _freelancer(client: AsyncClient, amounts: tuple[str, ...]) -> tuple[int, int]:
    """A business and a personal account, ``amounts`` invoiced oldest first."""
    business = await create_account(client, name="Business")
    personal = await create_account(client, name="Personal")
    invoices = await create_category(client, name="Invoices", type="income")
    for months_back, amount in zip(range(len(amounts), 0, -1), amounts, strict=True):
        response = await client.post(
            "/api/v1/transactions/",
            json=transaction_payload(
                business["id"],
                invoices["id"],
                amount=amount,
                type="income",
                date=str(_tenth(months_back)),
            ),
        )
        assert response.status_code == 201, response.text
    return int(business["id"]), int(personal["id"])


async def _proposal(client: AsyncClient, **params: Any) -> dict[str, Any]:
    response = await client.get(PROPOSAL, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_the_proposal_is_the_worst_month_and_the_buffer_its_surplus(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-SAL-001, KAL-SAL-002"""
    business, personal = await _freelancer(
        api_client, ("6000.00", "9000.00", "4000.00", "12000.00")
    )

    body = await _proposal(api_client)

    assert (body["salary"], body["worst"], body["best"]) == ("4000.00", "4000.00", "12000.00")
    assert body["final_buffer"] == "15000.00"
    assert body["has_enough_history"] is True
    assert (body["window_months"], body["window_choices"]) == (12, [6, 12, 24])
    assert [a["name"] for a in body["accounts"]] == ["Business", "Personal"]
    assert (body["default_from_account_id"], body["default_to_account_id"]) == (business, personal)
    assert body["create_refusal_key"] is None
    next_month = _tenth(-1).replace(day=1)
    assert body["suggested_start"] == str(next_month)


async def test_an_override_replays_the_buffer(api_client: AsyncClient) -> None:
    """Covers: KAL-SAL-003"""
    await _freelancer(api_client, ("6000.00", "9000.00", "4000.00", "12000.00"))

    body = await _proposal(api_client, override="5000.00", window_months=6)

    assert (body["salary"], body["final_buffer"]) == ("5000.00", "11000.00")


async def test_too_little_history_proposes_nothing(api_client: AsyncClient) -> None:
    """Covers: KAL-SAL-005"""
    await _freelancer(api_client, ("4000.00", "12000.00"))

    body = await _proposal(api_client)

    assert (body["has_enough_history"], body["required_months"]) == (False, 3)
    assert body["salary"] == "0.00"
    assert body["create_refusal_key"] == "salary.zero_salary"


async def test_one_account_cannot_pay_a_salary(api_client: AsyncClient) -> None:
    await create_account(api_client, name="Only")

    body = await _proposal(api_client, override="1000.00")

    assert body["create_refusal_key"] == "salary.need_two_accounts"
    assert body["default_from_account_id"] is None


async def test_creating_the_transfer(api_client: AsyncClient) -> None:
    """Covers: KAL-SAL-004"""
    business, personal = await _freelancer(
        api_client, ("6000.00", "9000.00", "4000.00", "12000.00")
    )

    created = await api_client.post(
        PLANS,
        json={
            "name": "  Salary  ",
            "amount": "4000.00",
            "from_account_id": business,
            "to_account_id": personal,
            "start_date": str(_tenth(-1).replace(day=1)),
        },
    )

    assert created.status_code == 201, created.text
    assert (created.json()["name"], created.json()["amount"]) == ("Salary", "4000.00")
    plan = (await api_client.get(f"/api/v1/planned-transactions/{created.json()['id']}")).json()
    assert (plan["type"], plan["frequency"], plan["account_id"], plan["target_account_id"]) == (
        "transfer",
        "monthly",
        business,
        personal,
    )


async def test_refusals(api_client: AsyncClient, api_client_unauth: AsyncClient) -> None:
    business, _personal = await _freelancer(api_client, ("6000.00", "9000.00", "4000.00"))
    base = {"name": "Salary", "amount": "4000.00", "start_date": str(TODAY)}

    assert (await api_client.get(PROPOSAL, params={"window_months": 7})).status_code == 422
    assert (await api_client.get(PROPOSAL, params={"override": "-1"})).status_code == 422

    same = await api_client.post(
        PLANS, json={**base, "from_account_id": business, "to_account_id": business}
    )
    assert same.json()["error"]["message_key"] == "errors.salary.source_target_differ"
    zero = await api_client.post(
        PLANS, json={**base, "amount": "0", "from_account_id": business, "to_account_id": 999999}
    )
    assert (zero.status_code, zero.json()["error"]["field"]) == (422, "amount")
    blank = await api_client.post(
        PLANS, json={**base, "name": "   ", "from_account_id": business, "to_account_id": 999999}
    )
    assert blank.json()["error"]["message_key"] == "errors.field.blank"
    missing = await api_client.post(
        PLANS, json={**base, "from_account_id": business, "to_account_id": 999999}
    )
    assert missing.status_code == 404

    assert (await api_client_unauth.get(PROPOSAL)).status_code == 401
    assert (await api_client_unauth.post(PLANS, json=base)).status_code == 401


async def test_another_familys_account_is_not_there(world: World) -> None:
    jan = world.new_browser()
    await jan.sign_in(world.kowalscy)
    ewa = world.new_browser()
    await ewa.sign_in(world.nowakowie)
    proof = await jan.proof()
    # Ids are counted per family: Jan's third account has an id Ewa's family lacks.
    for name in ("Konto", "Oszczędności", "Gotówka"):
        theirs = (
            await jan.http.post(
                "/api/v1/accounts/", json={"name": name, "type": "checking"}, headers=proof
            )
        ).json()
    ewa_proof = await ewa.proof()
    mine = (
        await ewa.http.post(
            "/api/v1/accounts/", json={"name": "Moje", "type": "checking"}, headers=ewa_proof
        )
    ).json()

    refused = await ewa.http.post(
        PLANS,
        json={
            "name": "Salary",
            "amount": "100.00",
            "from_account_id": mine["id"],
            "to_account_id": theirs["id"],
            "start_date": str(TODAY),
        },
        headers=ewa_proof,
    )

    assert refused.status_code == 404, refused.text
