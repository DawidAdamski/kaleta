# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/audit`` (Settings → History) and the writes of Settings → Import.

The history lists the family's newest changes, reverts one (404 for an entry it
does not hold, 409 for one it cannot revert) and is cleared. Reverting and
clearing are a member's own acts in the browser: a session with its CSRF token,
never a bearer token. Only changes to the family's ledger data can be reverted;
members, tokens and two-factor state cannot. The import rules tab edits,
switches and deletes rules over ``/api/v1/import-rules``. A refused write changes
nothing, which every refusal reads back.

Covers: KAL-HHS-015, KAL-CSV-017
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select

from kaleta.db import AsyncSessionFactory
from kaleta.db.base import Base
from kaleta.db.tenant_context import use_tenant
from kaleta.db.types import use_data_key
from kaleta.models.api_token import ApiToken
from kaleta.services.api_token_service import ApiTokenService
from kaleta.services.audit_service import REVERTIBLE_TABLES, AuditService
from tests.household_helpers import (
    add_payees,
    approved_partner,
    household_database,
    owner_with_data,
)
from tests.integration.browser_sessions import Browser, Family, World
from tests.integration.conftest import ACCOUNT_PAYLOAD

AUDIT = "/api/v1/audit"
ACCOUNTS = "/api/v1/accounts/"
PAYEES = "/api/v1/payees/"
RULES = "/api/v1/import-rules/"
TRANSACTIONS = "/api/v1/transactions/"

#: Tables that hold who may do what. None of them may ever become revertible.
SECURITY_TABLES = {
    "api_tokens",
    "users",
    "user_mfa",
    "audit_log",
    "app_events",
    "member_preferences",
    "notification_preferences",
    "notification_settings",
    "notifications",
    "notification_receipts",
    "bug_reports",
}
#: A name like one of these is about access, not money, whatever table it is.
SECURITY_NAME = re.compile(r"token|user|mfa|member|session|key|invit|tenant|passw|auth|audit")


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


async def _entry(client: AsyncClient, entry_id: int) -> dict[str, Any]:
    entry: dict[str, Any] = next(
        e for e in (await _history(client))["entries"] if e["id"] == entry_id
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


# ── Which tables a revert may touch ───────────────────────────────────────────


def test_no_table_about_access_is_revertible() -> None:
    tables = Base.metadata.tables
    assert set(tables) >= REVERTIBLE_TABLES, REVERTIBLE_TABLES - set(tables)
    assert not REVERTIBLE_TABLES & SECURITY_TABLES
    assert [name for name in REVERTIBLE_TABLES if SECURITY_NAME.search(name)] == []
    # A revert addresses its row by id.
    assert [name for name in REVERTIBLE_TABLES if "id" not in tables[name].c] == []
    # Every table is decided: ledger data, or about access.
    undecided = set(tables) - REVERTIBLE_TABLES - SECURITY_TABLES - {"transaction_tags"}
    assert undecided == set(), "decide whether these are ledger data or about access"


# ── A bearer token reads the history and may not change it ───────────────────


async def test_the_history_lists_a_change_with_its_fields(api_client: AsyncClient) -> None:
    """Covers: KAL-HHS-015 — a family of one is told no names."""
    await _renamed_payee(api_client)

    history = await _history(api_client)

    update = _newest(history, "payees", "UPDATE")
    assert update["changed_fields"] == ["name"]
    assert (update["reverted"], update["revertible"]) == (False, True)
    assert update["member_name"] is None
    assert history["household"] is False
    assert history["max_entries"] == 100
    ids = [e["id"] for e in history["entries"]]
    assert ids == sorted(ids, reverse=True)
    token = _newest(history, "api_tokens", "UPDATE")
    assert token["revertible"] is False


async def test_a_bearer_token_may_not_revert_or_clear(api_client: AsyncClient) -> None:
    payee_id = await _renamed_payee(api_client)
    update = _newest(await _history(api_client), "payees", "UPDATE")

    responses = [
        await api_client.post(f"{AUDIT}/{update['id']}/revert"),
        await api_client.delete(AUDIT),
    ]

    assert [(r.status_code, r.json()["error"]["code"]) for r in responses] == [
        (401, "unauthorized")
    ] * 2
    assert (await api_client.get(f"{PAYEES}{payee_id}")).json()["name"] == "Lidl"
    assert (await _entry(api_client, update["id"]))["reverted"] is False


# ── A browser reverts ─────────────────────────────────────────────────────────


@pytest.fixture
async def jan(world: World) -> Browser:
    browser = world.new_browser()
    await browser.sign_in(world.kowalscy)
    return browser


async def _expense(jan: Browser, proof: dict[str, str]) -> tuple[int, int]:
    """An account and an expense of 42.50 on 2026-10-01 in it: their ids."""
    account = await jan.http.post(ACCOUNTS, json=ACCOUNT_PAYLOAD, headers=proof)
    category = await jan.http.post(
        "/api/v1/categories/", json={"name": "Zakupy", "type": "expense"}, headers=proof
    )
    tx = await jan.http.post(
        TRANSACTIONS,
        json={
            "account_id": account.json()["id"],
            "category_id": category.json()["id"],
            "amount": "42.50",
            "type": "expense",
            "date": "2026-10-01",
            "description": "Biedronka",
        },
        headers=proof,
    )
    assert tx.status_code == 201, tx.text
    return int(account.json()["id"]), int(tx.json()["id"])


async def test_reverting_a_change_restores_the_old_value_once(jan: Browser) -> None:
    proof = await jan.proof()
    payee_id = await _renamed_payee(jan.http, **proof)
    update = _newest(await _history(jan.http), "payees", "UPDATE")

    reverted = await jan.http.post(f"{AUDIT}/{update['id']}/revert", headers=proof)

    assert reverted.status_code == 204, reverted.text
    assert (await jan.http.get(f"{PAYEES}{payee_id}")).json()["name"] == "Biedronka"
    again = await jan.http.post(f"{AUDIT}/{update['id']}/revert", headers=proof)
    assert _error(again) == (409, "already_reverted", "errors.audit.already_reverted")
    entry = await _entry(jan.http, update["id"])
    assert (entry["reverted"], entry["revertible"]) == (True, False)


async def test_reverting_an_unknown_entry_is_404(jan: Browser) -> None:
    response = await jan.http.post(f"{AUDIT}/987654/revert", headers=await jan.proof())

    assert _error(response) == (404, "not_found", "errors.audit.not_found")
    assert response.json()["error"]["params"] == {"audit_id": "987654"}


async def test_a_deleted_transaction_comes_back_with_its_date_and_amount(jan: Browser) -> None:
    """The snapshot keeps dates and amounts as text; the revert gives the columns their types."""
    proof = await jan.proof()
    _account_id, tx_id = await _expense(jan, proof)
    assert (await jan.http.delete(f"{TRANSACTIONS}{tx_id}", headers=proof)).status_code == 204
    deletion = _newest(await _history(jan.http), "transactions", "DELETE")

    reverted = await jan.http.post(f"{AUDIT}/{deletion['id']}/revert", headers=proof)

    assert reverted.status_code == 204, reverted.text
    back = (await jan.http.get(f"{TRANSACTIONS}{tx_id}")).json()
    assert (back["date"], back["amount"], back["description"]) == (
        "2026-10-01",
        "42.50",
        "Biedronka",
    )


async def test_an_update_of_a_date_an_amount_and_an_enum_is_reverted(jan: Browser) -> None:
    """Written back as plain JSON strings, the driver would refuse all three."""
    proof = await jan.proof()
    account_id, tx_id = await _expense(jan, proof)
    changed = await jan.http.put(
        f"{TRANSACTIONS}{tx_id}", json={"amount": "99.90", "date": "2026-11-15"}, headers=proof
    )
    assert changed.status_code == 200, changed.text
    tx_update = _newest(await _history(jan.http), "transactions", "UPDATE")
    assert {"amount", "date"} <= set(tx_update["changed_fields"])
    retyped = await jan.http.put(f"{ACCOUNTS}{account_id}", json={"type": "savings"}, headers=proof)
    assert retyped.status_code == 200, retyped.text
    account_update = _newest(await _history(jan.http), "accounts", "UPDATE")
    assert "type" in account_update["changed_fields"]

    for entry in (tx_update, account_update):
        reverted = await jan.http.post(f"{AUDIT}/{entry['id']}/revert", headers=proof)
        assert reverted.status_code == 204, reverted.text

    tx = (await jan.http.get(f"{TRANSACTIONS}{tx_id}")).json()
    assert (tx["date"], tx["amount"]) == ("2026-10-01", "42.50")
    assert (await jan.http.get(f"{ACCOUNTS}{account_id}")).json()["type"] == "checking"


async def test_a_revert_the_data_no_longer_allows_is_409_and_changes_nothing(
    jan: Browser,
) -> None:
    """The transaction's account is gone since: re-adding it would break the ledger."""
    proof = await jan.proof()
    account_id, tx_id = await _expense(jan, proof)
    assert (await jan.http.delete(f"{TRANSACTIONS}{tx_id}", headers=proof)).status_code == 204
    deletion = _newest(await _history(jan.http), "transactions", "DELETE")
    assert (await jan.http.delete(f"{ACCOUNTS}{account_id}", headers=proof)).status_code == 204

    refused = await jan.http.post(f"{AUDIT}/{deletion['id']}/revert", headers=proof)

    assert _error(refused) == (409, "revert_failed", "errors.audit.revert_failed")
    assert (await jan.http.get(f"{TRANSACTIONS}{tx_id}")).status_code == 404
    assert (await _entry(jan.http, deletion["id"]))["reverted"] is False


async def test_a_change_to_a_record_that_is_gone_is_409_and_stays(jan: Browser) -> None:
    """Undoing a rename or an addition of a payee deleted since would change nothing."""
    proof = await jan.proof()
    payee_id = await _renamed_payee(jan.http, **proof)
    history = await _history(jan.http)
    update = _newest(history, "payees", "UPDATE")
    insert = _newest(history, "payees", "INSERT")
    assert (await jan.http.delete(f"{PAYEES}{payee_id}", headers=proof)).status_code == 204

    refused = [
        await jan.http.post(f"{AUDIT}/{entry['id']}/revert", headers=proof)
        for entry in (update, insert)
    ]

    assert [_error(r) for r in refused] == [(409, "record_gone", "errors.audit.record_gone")] * 2
    for entry in (update, insert):
        assert (await _entry(jan.http, entry["id"]))["reverted"] is False
    assert (await jan.http.get(f"{PAYEES}{payee_id}")).status_code == 404


async def _token_rows(family: Family) -> list[tuple[int, bool]]:
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            rows = await session.execute(
                select(ApiToken.id, ApiToken.revoked_at).order_by(ApiToken.id)
            )
            return [(row.id, row.revoked_at is not None) for row in rows]


async def test_a_revoked_token_cannot_be_revived_by_a_revert(world: World, jan: Browser) -> None:
    """Revoking a token, or making one, is not a change a revert may undo."""
    family = world.kowalscy
    await family.bearer_token()
    with use_tenant(family.member.context(family.key)), use_data_key(family.key):
        async with AsyncSessionFactory() as session:
            assert await ApiTokenService(session).revoke_all(user_id=family.member.user_id) == 1
    history = await _history(jan.http)
    revocation = _newest(history, "api_tokens", "UPDATE")
    creation = _newest(history, "api_tokens", "INSERT")
    assert "revoked_at" in revocation["changed_fields"]
    before = await _token_rows(family)
    proof = await jan.proof()

    refused = [
        await jan.http.post(f"{AUDIT}/{entry['id']}/revert", headers=proof)
        for entry in (revocation, creation, _newest(history, "api_token", "AUTH"))
    ]

    assert [_error(r) for r in refused] == [
        (409, "not_revertible", "errors.audit.not_revertible")
    ] * 3
    assert before == [(before[0][0], True)]
    assert await _token_rows(family) == before


async def test_clearing_empties_the_history(jan: Browser) -> None:
    proof = await jan.proof()
    await _renamed_payee(jan.http, **proof)

    cleared = await jan.http.delete(AUDIT, headers=proof)

    assert cleared.status_code == 204
    assert (await _history(jan.http))["entries"] == []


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


async def _rule(browser: Browser) -> int:
    proof = await browser.proof()
    account = await browser.http.post(ACCOUNTS, json=ACCOUNT_PAYLOAD, headers=proof)
    assert account.status_code == 201, account.text
    rule = await browser.http.post(
        RULES,
        json={"filename_pattern": "mbank-*.csv", "account_id": account.json()["id"]},
        headers=proof,
    )
    assert rule.status_code == 201, rule.text
    return int(rule.json()["id"])


async def test_a_browser_switches_reverts_and_deletes_a_rule(jan: Browser) -> None:
    """Covers: KAL-CSV-017 — switched off, the rule stays listed; deleted, it is gone."""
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


async def test_a_write_without_the_csrf_token_changes_nothing(jan: Browser) -> None:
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


async def test_another_familys_entries_and_rules_are_not_found(world: World, jan: Browser) -> None:
    ewa = world.new_browser()
    await ewa.sign_in(world.nowakowie)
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


# ── What a rule update may say ────────────────────────────────────────────────


async def _api_rule(client: AsyncClient) -> int:
    account = await client.post(ACCOUNTS, json=ACCOUNT_PAYLOAD)
    rule = await client.post(
        RULES, json={"filename_pattern": "mbank-*.csv", "account_id": account.json()["id"]}
    )
    return int(rule.json()["id"])


async def test_a_rule_update_may_not_null_a_required_field(api_client: AsyncClient) -> None:
    rule_id = await _api_rule(api_client)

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


async def test_a_blank_pattern_or_a_gone_account_is_refused_at_its_field(
    api_client: AsyncClient,
) -> None:
    """The form shows these at the field, translated, and stays open."""
    rule_id = await _api_rule(api_client)

    refused = [
        await api_client.put(f"{RULES}{rule_id}", json=body)
        for body in ({"filename_pattern": ""}, {"filename_pattern": "  "}, {"account_id": 987654})
    ]

    assert [
        (r.status_code, r.json()["error"]["message_key"], r.json()["error"]["field"])
        for r in refused
    ] == [
        (422, "errors.import_rule.pattern_empty", "filename_pattern"),
        (422, "errors.import_rule.pattern_empty", "filename_pattern"),
        (404, "errors.import_rule.account_not_found", "account_id"),
    ]
    assert (await api_client.get(f"{RULES}{rule_id}")).json()["filename_pattern"] == "mbank-*.csv"
