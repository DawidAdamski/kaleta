# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/audit`` (Settings → History) and the writes of Settings → Import.

The history lists the family's newest changes, reverts one (404 for an entry it
does not hold, 409 for one it cannot revert) and is cleared. The import rules
tab edits, switches and deletes rules over ``/api/v1/import-rules``. A browser
writes both with its session and CSRF token; a write without them, or aimed at
another family's row, is refused and changes nothing.

Covers: KAL-HHS-015, KAL-CSV-017
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient, Response

from kaleta.db import AsyncSessionFactory
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.services.audit_service import AuditService
from tests.household_helpers import (
    add_payees,
    approved_partner,
    household_database,
    owner_with_data,
)
from tests.integration.browser_sessions import Browser, Family, World
from tests.integration.conftest import ACCOUNT_PAYLOAD, create_category

AUDIT = "/api/v1/audit"
PAYEES = "/api/v1/payees/"
RULES = "/api/v1/import-rules/"
TRANSACTIONS = "/api/v1/transactions/"


async def _history(client: AsyncClient) -> dict[str, Any]:
    response = await client.get(AUDIT)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _newest(history: dict[str, Any], table: str, operation: str) -> dict[str, Any]:
    entry: dict[str, Any] = next(
        e for e in history["entries"] if e["table_name"] == table and e["operation"] == operation
    )
    return entry


def _error(response: Response) -> tuple[int, str, str | None]:
    error = response.json()["error"]
    return response.status_code, error["code"], error.get("message_key")


async def _renamed_payee(client: AsyncClient, **headers: str) -> int:
    created = await client.post(PAYEES, json={"name": "Biedronka"}, headers=headers)
    assert created.status_code == 201, created.text
    payee_id = int(created.json()["id"])
    renamed = await client.put(f"{PAYEES}{payee_id}", json={"name": "Lidl"}, headers=headers)
    assert renamed.status_code == 200, renamed.text
    return payee_id


# ── The history, as a family of one ──────────────────────────────────────────


async def test_the_history_lists_a_change_with_its_fields(api_client: AsyncClient) -> None:
    """Covers: KAL-HHS-015 — a family of one is told no names."""
    await _renamed_payee(api_client)

    history = await _history(api_client)

    update = _newest(history, "payees", "UPDATE")
    assert update["changed_fields"] == ["name"]
    assert update["reverted"] is False
    assert update["member_name"] is None
    assert history["household"] is False
    assert history["max_entries"] == 100
    ids = [e["id"] for e in history["entries"]]
    assert ids == sorted(ids, reverse=True)


async def test_reverting_a_change_restores_the_old_value_once(api_client: AsyncClient) -> None:
    payee_id = await _renamed_payee(api_client)
    update = _newest(await _history(api_client), "payees", "UPDATE")

    reverted = await api_client.post(f"{AUDIT}/{update['id']}/revert")

    assert reverted.status_code == 204, reverted.text
    assert (await api_client.get(f"{PAYEES}{payee_id}")).json()["name"] == "Biedronka"
    again = await api_client.post(f"{AUDIT}/{update['id']}/revert")
    assert _error(again) == (409, "already_reverted", "errors.audit.already_reverted")
    entry = next(e for e in (await _history(api_client))["entries"] if e["id"] == update["id"])
    assert entry["reverted"] is True


async def test_reverting_an_unknown_entry_is_404(api_client: AsyncClient) -> None:
    response = await api_client.post(f"{AUDIT}/987654/revert")

    assert _error(response) == (404, "not_found", "errors.audit.not_found")
    assert response.json()["error"]["params"] == {"audit_id": "987654"}


async def test_a_deleted_transaction_comes_back_with_its_date_and_amount(
    api_client: AsyncClient,
) -> None:
    """The snapshot keeps dates and amounts as text; the revert gives the columns their types."""
    account = await api_client.post("/api/v1/accounts/", json=ACCOUNT_PAYLOAD)
    tx = await api_client.post(
        TRANSACTIONS,
        json={
            "account_id": account.json()["id"],
            "amount": "42.50",
            "type": "expense",
            "category_id": (await create_category(api_client, name="Zakupy"))["id"],
            "date": "2026-10-01",
            "description": "Biedronka",
        },
    )
    assert tx.status_code == 201, tx.text
    tx_id = tx.json()["id"]
    assert (await api_client.delete(f"{TRANSACTIONS}{tx_id}")).status_code == 204
    deletion = _newest(await _history(api_client), "transactions", "DELETE")

    reverted = await api_client.post(f"{AUDIT}/{deletion['id']}/revert")

    assert reverted.status_code == 204, reverted.text
    back = (await api_client.get(f"{TRANSACTIONS}{tx_id}")).json()
    assert (back["date"], back["amount"], back["description"]) == (
        "2026-10-01",
        "42.50",
        "Biedronka",
    )


async def test_a_revert_the_data_no_longer_allows_is_409_and_changes_nothing(
    api_client: AsyncClient,
) -> None:
    """The transaction's account is gone since: re-adding it would break the ledger."""
    account = await api_client.post("/api/v1/accounts/", json=ACCOUNT_PAYLOAD)
    account_id = account.json()["id"]
    tx = await api_client.post(
        TRANSACTIONS,
        json={
            "account_id": account_id,
            "amount": "42.50",
            "type": "expense",
            "category_id": (await create_category(api_client, name="Zakupy"))["id"],
            "date": "2026-10-01",
            "description": "Biedronka",
        },
    )
    tx_id = tx.json()["id"]
    assert (await api_client.delete(f"{TRANSACTIONS}{tx_id}")).status_code == 204
    deletion = _newest(await _history(api_client), "transactions", "DELETE")
    assert (await api_client.delete(f"/api/v1/accounts/{account_id}")).status_code == 204

    refused = await api_client.post(f"{AUDIT}/{deletion['id']}/revert")

    assert _error(refused) == (409, "revert_failed", "errors.audit.revert_failed")
    assert (await api_client.get(f"{TRANSACTIONS}{tx_id}")).status_code == 404
    entry = next(e for e in (await _history(api_client))["entries"] if e["id"] == deletion["id"])
    assert entry["reverted"] is False


async def test_a_sign_in_or_token_entry_is_not_a_change_to_revert(
    api_client: AsyncClient,
) -> None:
    """The client's own token was recorded when it was made; it is history, not a change."""
    token = _newest(await _history(api_client), "api_token", "AUTH")

    refused = await api_client.post(f"{AUDIT}/{token['id']}/revert")

    assert _error(refused) == (409, "not_revertible", "errors.audit.not_revertible")


async def test_clearing_empties_the_history(api_client: AsyncClient) -> None:
    await _renamed_payee(api_client)
    before = {e["id"] for e in (await _history(api_client))["entries"]}

    cleared = await api_client.delete(AUDIT)

    assert cleared.status_code == 204
    # A bearer request itself records the token's last use; nothing older is left.
    after = {e["id"] for e in (await _history(api_client))["entries"]}
    assert before and not before & after


# ── A household says who ──────────────────────────────────────────────────────


@pytest.fixture
async def household_db() -> AsyncIterator[str]:
    async with household_database() as url:
        yield url


async def test_a_household_history_names_who_made_each_change(household_db: str) -> None:
    """Covers: KAL-HHS-015"""
    owner = await owner_with_data(household_db)
    partner = await approved_partner(household_db, owner)
    partner_key = partner.unlocked_key()
    assert partner_key is not None
    await add_payees(partner, partner_key, "Lidl")
    key = owner.unlocked_key()
    assert key is not None

    with use_tenant(owner.context(key)), use_data_key(key):
        async with AsyncSessionFactory() as session:
            history = await AuditService(session).history()

    assert history.household is True
    added = [
        item.member_name
        for item in history.entries
        if item.entry.table_name == "payees" and item.entry.operation == "INSERT"
    ]
    assert added == ["ania", "jan", "jan"]


# ── What a browser may write ──────────────────────────────────────────────────


async def _signed_in(world: World, family: Family) -> Browser:
    browser = world.new_browser()
    await browser.sign_in(family)
    return browser


async def _rule(browser: Browser) -> int:
    proof = await browser.proof()
    account = await browser.http.post("/api/v1/accounts/", json=ACCOUNT_PAYLOAD, headers=proof)
    assert account.status_code == 201, account.text
    rule = await browser.http.post(
        RULES,
        json={"filename_pattern": "mbank-*.csv", "account_id": account.json()["id"]},
        headers=proof,
    )
    assert rule.status_code == 201, rule.text
    return int(rule.json()["id"])


async def test_a_browser_reverts_edits_and_deletes_with_its_proof(world: World) -> None:
    """Covers: KAL-CSV-017 — switched off, the rule stays listed; deleted, it is gone."""
    jan = await _signed_in(world, world.kowalscy)
    rule_id = await _rule(jan)
    proof = await jan.proof()

    switched = await jan.http.put(f"{RULES}{rule_id}", json={"is_active": False}, headers=proof)
    assert (switched.status_code, switched.json()["is_active"]) == (200, False)
    assert [r["id"] for r in (await jan.http.get(RULES)).json()] == [rule_id]
    update = _newest(await _history(jan.http), "import_rules", "UPDATE")
    reverted = await jan.http.post(f"{AUDIT}/{update['id']}/revert", headers=proof)
    assert reverted.status_code == 204, reverted.text
    assert (await jan.http.get(f"{RULES}{rule_id}")).json()["is_active"] is True
    deleted = await jan.http.delete(f"{RULES}{rule_id}", headers=proof)
    assert deleted.status_code == 204
    assert (await jan.http.get(RULES)).json() == []
    cleared = await jan.http.delete(AUDIT, headers=proof)
    assert cleared.status_code == 204


async def test_a_browser_that_never_signed_in_cannot_write(world: World) -> None:
    stranger = world.new_browser()

    responses = [
        await stranger.http.post(f"{AUDIT}/1/revert"),
        await stranger.http.delete(AUDIT),
        await stranger.http.put(f"{RULES}1", json={"is_active": False}),
        await stranger.http.delete(f"{RULES}1"),
    ]

    assert [(r.status_code, r.json()["error"]["code"]) for r in responses] == [
        (401, "unauthorized")
    ] * 4


async def test_a_write_without_the_csrf_token_changes_nothing(world: World) -> None:
    jan = await _signed_in(world, world.kowalscy)
    rule_id = await _rule(jan)
    before = await _history(jan.http)
    newest = before["entries"][0]["id"]
    same_origin = {"Sec-Fetch-Site": "same-origin"}

    responses = [
        await jan.http.post(f"{AUDIT}/{newest}/revert", headers=same_origin),
        await jan.http.delete(AUDIT, headers=same_origin),
        await jan.http.put(f"{RULES}{rule_id}", json={"is_active": False}, headers=same_origin),
        await jan.http.delete(f"{RULES}{rule_id}", headers=same_origin),
    ]

    assert [(r.status_code, r.json()["error"]["code"]) for r in responses] == [
        (403, "csrf_failed")
    ] * 4
    assert await _history(jan.http) == before
    assert (await jan.http.get(f"{RULES}{rule_id}")).json()["is_active"] is True


async def test_another_familys_entries_and_rules_are_not_found(world: World) -> None:
    jan = await _signed_in(world, world.kowalscy)
    ewa = await _signed_in(world, world.nowakowie)
    rule_id = await _rule(jan)
    await _renamed_payee(jan.http, **(await jan.proof()))
    jans = await _history(jan.http)
    theirs = {e["id"] for e in (await _history(ewa.http))["entries"]}
    foreign = next(e["id"] for e in jans["entries"] if e["id"] not in theirs)
    proof = await ewa.proof()

    responses = [
        await ewa.http.post(f"{AUDIT}/{foreign}/revert", headers=proof),
        await ewa.http.put(f"{RULES}{rule_id}", json={"is_active": False}, headers=proof),
        await ewa.http.delete(f"{RULES}{rule_id}", headers=proof),
    ]

    assert [_error(r) for r in responses] == [
        (404, "not_found", "errors.audit.not_found"),
        (404, "not_found", "errors.import_rule.not_found"),
        (404, "not_found", "errors.import_rule.not_found"),
    ]
    assert await _history(jan.http) == jans
    assert (await jan.http.get(f"{RULES}{rule_id}")).json()["is_active"] is True


async def test_a_rule_update_may_not_null_a_required_field(api_client: AsyncClient) -> None:
    account = await api_client.post("/api/v1/accounts/", json=ACCOUNT_PAYLOAD)
    rule = await api_client.post(
        RULES, json={"filename_pattern": "mbank-*.csv", "account_id": account.json()["id"]}
    )
    rule_id = rule.json()["id"]

    refused = [
        await api_client.put(f"{RULES}{rule_id}", json={field: None})
        for field in ("filename_pattern", "account_id", "column_mapping", "is_active")
    ]

    assert [(r.status_code, r.json()["error"]["field"]) for r in refused] == [
        (422, "filename_pattern"),
        (422, "account_id"),
        (422, "column_mapping"),
        (422, "is_active"),
    ]
    assert (await api_client.get(f"{RULES}{rule_id}")).json()["filename_pattern"] == "mbank-*.csv"
