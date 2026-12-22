# SPDX-License-Identifier: AGPL-3.0-or-later
"""What ``/api/v1/payees`` gives the payees screen, and how it refuses.

Covers: KAL-PAY-010, KAL-PAY-011, KAL-PAY-012

Names and counts are the literals of the KAL-PAY scenarios.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from kaleta.exceptions import ConflictError
from kaleta.models.payee import Payee
from kaleta.services import PayeeService
from tests.integration.conftest import (
    create_account,
    create_category,
    create_payee,
    transaction_payload,
)

PAYEES = "/api/v1/payees"


def _error(response: Response) -> dict[str, Any]:
    error: dict[str, Any] = response.json()["error"]
    return error


async def _names(client: AsyncClient) -> list[str]:
    return [payee["name"] for payee in (await client.get(f"{PAYEES}/")).json()]


async def _spend(client: AsyncClient, payee_id: int, times: int) -> list[int]:
    """Give a payee transactions; one account and category serve them all."""
    account = await create_account(client, name=f"Konto {payee_id}")
    category = await create_category(client, name=f"Zakupy {payee_id}")
    ids: list[int] = []
    for _ in range(times):
        body = transaction_payload(account["id"], category["id"], payee_id=payee_id)
        response = await client.post("/api/v1/transactions/", json=body)
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


# ── The list ─────────────────────────────────────────────────────────────────


async def test_the_list_has_counts_and_identities(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-011"""
    lidl = await create_payee(api_client, name="Lidl")
    await create_payee(api_client, name="Biedronka")
    await api_client.post(f"{PAYEES}/{lidl['id']}/identities", json={"pattern": "LIDL POZNAN"})
    await _spend(api_client, lidl["id"], 2)

    body = (await api_client.get(f"{PAYEES}/")).json()

    assert [
        (p["name"], p["transaction_count"], [i["pattern"] for i in p["identities"]]) for p in body
    ] == [("Biedronka", 0, ["Biedronka"]), ("Lidl", 2, ["Lidl", "LIDL POZNAN"])]
    # One payee on its own is as it was.
    alone = (await api_client.get(f"{PAYEES}/{lidl['id']}")).json()
    assert "transaction_count" not in alone
    assert "identities" not in alone


async def test_a_longer_list_needs_no_more_queries(
    api_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    """Covers: KAL-PAY-011"""
    statements: list[str] = []

    def _record(_conn: object, _cursor: object, statement: str, *_rest: object) -> None:
        statements.append(statement)

    async def _queries() -> int:
        statements.clear()
        assert (await api_client.get(f"{PAYEES}/")).status_code == 200
        return len(statements)

    await create_payee(api_client, name="Biedronka")
    await api_client.get(f"{PAYEES}/")
    event.listen(db_engine.sync_engine, "before_cursor_execute", _record)
    try:
        with_one = await _queries()
        for name in ("Lidl", "Kaufland", "ORLEN SA", "Pasibus", "Kiosk Ruch"):
            await create_payee(api_client, name=name)
        assert await _queries() == with_one
    finally:
        event.remove(db_engine.sync_engine, "before_cursor_execute", _record)


async def test_a_row_older_than_the_rules_can_still_be_read(
    api_client: AsyncClient, session: AsyncSession
) -> None:
    """Covers: KAL-PAY-011"""
    payee = Payee(name="  ", website="w" * 501, notes="")
    session.add(payee)
    await session.commit()

    listed = await api_client.get(f"{PAYEES}/")
    alone = await api_client.get(f"{PAYEES}/{payee.id}")

    assert (listed.status_code, alone.status_code) == (200, 200)
    assert (alone.json()["name"], len(alone.json()["website"]), alone.json()["notes"]) == (
        "  ",
        501,
        "",
    )


# ── Look-alikes ──────────────────────────────────────────────────────────────


async def test_look_alikes_name_the_payee_to_keep(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-012"""
    company = await create_payee(api_client, name="LIDL SP. Z O.O.")
    shop = await create_payee(api_client, name="Lidl 1234 Warszawa")
    await create_payee(api_client, name="Pasibus")

    tied = (await api_client.get(f"{PAYEES}/look-alikes")).json()
    assert [group["keeper_id"] for group in tied] == [company["id"]]

    await _spend(api_client, shop["id"], 1)
    response = await api_client.get(f"{PAYEES}/look-alikes")
    assert response.status_code == 200
    assert response.json() == [
        {
            "keeper_id": shop["id"],
            "items": [
                {"id": company["id"], "name": "LIDL SP. Z O.O.", "transaction_count": 0},
                {"id": shop["id"], "name": "Lidl 1234 Warszawa", "transaction_count": 1},
            ],
        }
    ]


async def test_the_distance_decides_what_looks_alike(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-012"""
    await create_payee(api_client, name="Netflix")
    await create_payee(api_client, name="Netflaz")

    async def _groups(query: str) -> int:
        return len((await api_client.get(f"{PAYEES}/look-alikes{query}")).json())

    assert await _groups("?max_distance=1") == 0
    assert await _groups("?max_distance=2") == 1
    assert await _groups("") == 1
    for wrong in ("0", "6", "two"):
        response = await api_client.get(f"{PAYEES}/look-alikes?max_distance={wrong}")
        assert response.status_code == 422


# ── What may be saved ────────────────────────────────────────────────────────


async def test_two_payees_cannot_have_one_name(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-010"""
    biedronka = await create_payee(api_client, name="Biedronka")
    lidl = await create_payee(api_client, name="Lidl")

    refused = [
        await api_client.post(f"{PAYEES}/", json={"name": "Biedronka"}),
        await api_client.post(f"{PAYEES}/", json={"name": "  Biedronka "}),
        await api_client.put(f"{PAYEES}/{lidl['id']}", json={"name": "Biedronka"}),
    ]

    for response in refused:
        assert response.status_code == 409
        assert _error(response) == {
            "code": "conflict",
            "message": "A payee named 'Biedronka' already exists",
            "message_key": "errors.payee.name_exists",
            "params": {"name": "Biedronka"},
            "field": "name",
        }
    assert await _names(api_client) == ["Biedronka", "Lidl"]
    # A payee may keep its own name.
    kept = await api_client.put(
        f"{PAYEES}/{biedronka['id']}", json={"name": "Biedronka", "city": "Inowrocław"}
    )
    assert (kept.status_code, kept.json()["city"]) == (200, "Inowrocław")


async def test_a_payee_is_saved_without_stray_space(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-002"""
    created = await create_payee(
        api_client, name=" ORLEN SA ", city=" Płock ", website="  ", notes=""
    )
    fields = ("name", "city", "website", "notes")
    assert [created[f] for f in fields] == ["ORLEN SA", "Płock", None, None]

    cleared = await api_client.put(f"{PAYEES}/{created['id']}", json={"city": " "})
    assert [cleared.json()[f] for f in fields] == ["ORLEN SA", None, None, None]


@pytest.mark.parametrize("name", ["", "   ", None])
async def test_a_payee_needs_a_name(api_client: AsyncClient, name: str | None) -> None:
    """Covers: KAL-PAY-009"""
    payee = await create_payee(api_client, name="Biedronka")

    response = await api_client.put(f"{PAYEES}/{payee['id']}", json={"name": name})
    assert response.status_code == 422
    assert (_error(response)["message_key"], _error(response)["field"]) == (
        "payees.name_required",
        "name",
    )
    assert (await api_client.post(f"{PAYEES}/", json={"name": name})).status_code == 422
    assert await _names(api_client) == ["Biedronka"]


async def test_text_that_is_too_long_is_refused_at_its_field(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-002 — the length counts after the space around it is gone."""
    response = await api_client.post(f"{PAYEES}/", json={"name": "ORLEN SA", "phone": "1" * 51})
    assert response.status_code == 422
    error = _error(response)
    assert (error["message_key"], error["params"], error["field"]) == (
        "errors.field.too_long",
        {"max_length": "50"},
        "phone",
    )
    padded = {"name": "ORLEN SA", "phone": "  " + "1" * 50}
    assert (await api_client.post(f"{PAYEES}/", json=padded)).status_code == 201


# ── Identities ───────────────────────────────────────────────────────────────


async def test_an_identity_loses_its_padding_before_it_is_measured(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-PID-004"""
    lidl = await create_payee(api_client, name="Lidl sp z o o")
    url = f"{PAYEES}/{lidl['id']}/identities"

    padded = await api_client.post(url, json={"pattern": f"  LIDL{' ' * 200}POZNAN "})
    assert (padded.status_code, padded.json()["pattern"]) == (201, "LIDL POZNAN")
    renamed = await api_client.put(f"{url}/{padded.json()['id']}", json={"pattern": "LIDL   12"})
    assert renamed.json()["pattern"] == "LIDL 12"

    blank = await api_client.post(url, json={"pattern": "   "})
    assert blank.status_code == 422
    assert (_error(blank)["message_key"], _error(blank)["field"]) == (
        "errors.field.blank",
        "pattern",
    )


async def test_identity_refusals_say_what_to_show_and_where(api_client: AsyncClient) -> None:
    """Covers: KAL-PID-008, KAL-PID-013"""
    lidl = await create_payee(api_client, name="Lidl sp z o o")
    kaufland = await create_payee(api_client, name="Kaufland")
    url = f"{PAYEES}/{kaufland['id']}/identities"
    only = (await api_client.get(url)).json()[0]

    taken = _error(await api_client.post(url, json={"pattern": "lidl SP z o o"}))
    owned = _error(await api_client.post(url, json={"pattern": "KAUFLAND"}))
    last = _error(await api_client.delete(f"{url}/{only['id']}"))
    gone = _error(await api_client.delete(f"{PAYEES}/{lidl['id']}/identities/{only['id']}"))

    assert (taken["message_key"], taken["field"], taken["params"]) == (
        "errors.payee.identity_taken",
        "pattern",
        {"pattern": "lidl SP z o o", "owner": "Lidl sp z o o"},
    )
    assert (owned["message_key"], owned["field"]) == (
        "errors.payee.identity_already_owned",
        "pattern",
    )
    assert (last["code"], last["message_key"], "field" in last) == (
        "last_identity",
        "errors.payee.last_identity",
        False,
    )
    assert gone["message_key"] == "errors.payee.identity_not_found"


async def test_payees_marked_as_different_are_not_suggested_again(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-PAY-013"""
    shop = await create_payee(api_client, name="Żabka")
    nano = await create_payee(api_client, name="Żabka Nano")
    assert len((await api_client.get(f"{PAYEES}/look-alikes")).json()) == 1

    dismissed = await api_client.post(
        f"{PAYEES}/merges/proposals/dismiss", json={"left_id": nano["id"], "right_id": shop["id"]}
    )

    assert dismissed.status_code == 204
    assert (await api_client.get(f"{PAYEES}/look-alikes")).json() == []


async def test_the_list_follows_the_polish_alphabet(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-011"""
    for name in ("Żabka", "Zoo", "Łakocie", "Media", "Ćwiartka", "Delikatesy", "Lidl"):
        await create_payee(api_client, name=name)
    expected = ["Ćwiartka", "Delikatesy", "Lidl", "Łakocie", "Media", "Zoo", "Żabka"]
    assert await _names(api_client) == expected


# ── Merging ──────────────────────────────────────────────────────────────────


async def test_a_merge_moves_everything_that_named_the_payee(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-007"""
    orlen = await create_payee(api_client, name="ORLEN SA")
    station = await create_payee(api_client, name="ORLEN STACJA 401")
    [transaction] = await _spend(api_client, station["id"], 1)
    account = await create_account(api_client, name="mKonto")
    category = await create_category(api_client, name="Paliwo")
    plan = await api_client.post(
        "/api/v1/planned-transactions/",
        json={
            "name": "Myjnia",
            "amount": "30.00",
            "type": "expense",
            "account_id": account["id"],
            "category_id": category["id"],
            "payee_id": station["id"],
            "frequency": "monthly",
            "start_date": "2026-01-10",
        },
    )
    assert plan.status_code == 201, plan.text
    subscription = await api_client.post(
        "/api/v1/subscriptions/",
        json={
            "name": "Abonament",
            "amount": "49.00",
            "cadence_days": 30,
            "payee_id": station["id"],
            "first_seen_at": "2026-01-10",
        },
    )
    assert subscription.status_code == 201, subscription.text

    merged = await api_client.post(
        f"{PAYEES}/merge", json={"keep_id": orlen["id"], "merge_ids": [station["id"]]}
    )

    assert merged.json() == {"deleted": 1}
    for url in (
        f"/api/v1/transactions/{transaction}",
        f"/api/v1/planned-transactions/{plan.json()['id']}",
        f"/api/v1/subscriptions/{subscription.json()['id']}",
    ):
        assert (await api_client.get(url)).json()["payee_id"] == orlen["id"], url


async def test_a_merge_that_is_refused_changes_nothing(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-007"""
    orlen = await create_payee(api_client, name="ORLEN SA")
    station = await create_payee(api_client, name="ORLEN STACJA 401")
    await create_payee(api_client, name="Pasibus")
    [transaction] = await _spend(api_client, station["id"], 1)

    async def _refusal(**body: object) -> tuple[int, str, str | None]:
        response = await api_client.post(f"{PAYEES}/merge", json=body)
        error = _error(response)
        return response.status_code, error["message_key"], error.get("field")

    ids = [station["id"]]
    assert await _refusal(keep_id=999_999, merge_ids=ids) == (404, "errors.payee.not_found", None)
    # One that is gone: whoever sent this saw an old list.
    assert await _refusal(keep_id=orlen["id"], merge_ids=[*ids, 999_999]) == (
        404,
        "errors.housekeeping.rows_gone",
        None,
    )
    assert await _refusal(keep_id=orlen["id"], merge_ids=[orlen["id"], *ids]) == (
        422,
        "errors.payee.keeper_in_merge",
        "merge_ids",
    )
    assert await _refusal(keep_id=orlen["id"], merge_ids=ids, new_name="Pasibus") == (
        409,
        "errors.payee.name_exists",
        "new_name",
    )
    assert await _refusal(keep_id=orlen["id"], merge_ids=ids, new_name="x" * 201) == (
        422,
        "errors.field.too_long",
        "new_name",
    )

    assert await _names(api_client) == ["ORLEN SA", "ORLEN STACJA 401", "Pasibus"]
    kept = (await api_client.get(f"/api/v1/transactions/{transaction}")).json()
    assert kept["payee_id"] == station["id"]


async def test_a_merge_that_fails_half_way_changes_nothing(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers: KAL-PAY-007"""
    orlen = await create_payee(api_client, name="ORLEN SA")
    station = await create_payee(api_client, name="ORLEN STACJA 401")
    [transaction] = await _spend(api_client, station["id"], 1)

    async def _fail(_service: PayeeService, _payee_id: int, _name: str) -> None:
        raise ConflictError("somebody was faster")

    # The last step: by now the transactions are moved and the payee is deleted.
    monkeypatch.setattr(PayeeService, "add_name_identity", _fail)
    response = await api_client.post(
        f"{PAYEES}/merge",
        json={"keep_id": orlen["id"], "merge_ids": [station["id"]], "new_name": "Orlen"},
    )

    assert response.status_code == 409
    assert await _names(api_client) == ["ORLEN SA", "ORLEN STACJA 401"]
    kept = (await api_client.get(f"/api/v1/transactions/{transaction}")).json()
    assert kept["payee_id"] == station["id"]


async def test_a_merge_takes_a_bounded_list_of_real_ids(api_client: AsyncClient) -> None:
    """Covers: KAL-PAY-007"""
    orlen = await create_payee(api_client, name="ORLEN SA")
    for ids in ([*range(10_000, 11_001)], [2**31], [0]):
        response = await api_client.post(
            f"{PAYEES}/merge", json={"keep_id": orlen["id"], "merge_ids": ids}
        )
        assert response.status_code == 422


async def test_every_missing_payee_is_told_in_the_members_language(
    api_client: AsyncClient,
) -> None:
    """Covers: KAL-PAY-003, KAL-PAY-005"""
    fresh = await create_payee(api_client, name="Biedronka")
    missing = [
        await api_client.get(f"{PAYEES}/999999"),
        await api_client.put(f"{PAYEES}/999999", json={"name": "Lidl"}),
        await api_client.delete(f"{PAYEES}/999999"),
        await api_client.get(f"{PAYEES}/999999/last-used"),
        await api_client.get(f"{PAYEES}/999999/identities"),
        await api_client.post(f"{PAYEES}/999999/identities", json={"pattern": "LIDL"}),
        await api_client.post(
            f"{PAYEES}/merges/proposals/dismiss", json={"left_id": fresh["id"], "right_id": 999999}
        ),
    ]
    assert {(r.status_code, _error(r)["message_key"]) for r in missing} == {
        (404, "errors.payee.not_found")
    }
    unused = await api_client.get(f"{PAYEES}/{fresh['id']}/last-used")
    assert _error(unused)["message_key"] == "errors.payee.never_used"
    itself = await api_client.post(
        f"{PAYEES}/merges/proposals/dismiss",
        json={"left_id": fresh["id"], "right_id": fresh["id"]},
    )
    assert _error(itself)["message_key"] == "errors.payee.paired_with_itself"
