# SPDX-License-Identifier: AGPL-3.0-or-later
"""Integration tests for /api/v1/accounts."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.conftest import ACCOUNT_PAYLOAD, create_account, create_category

URL = "/api/v1/accounts/"


async def _book(client: AsyncClient, account_id: int, amount: str, day: str) -> None:
    category = await create_category(client, name=f"Jedzenie {account_id} {day}")
    body = {
        "account_id": account_id,
        "category_id": category["id"],
        "amount": amount,
        "type": "expense",
        "date": day,
    }
    (await client.post("/api/v1/transactions/", json=body)).raise_for_status()


def _refusal(response: Any) -> tuple[int, str | None, str | None]:
    error = response.json()["error"]
    return response.status_code, error.get("message_key"), error.get("field")


class TestListAccounts:
    async def test_list_empty(self, api_client: AsyncClient):
        resp = await api_client.get("/api/v1/accounts/")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_returns_created_accounts(self, api_client: AsyncClient):
        created = await create_account(api_client)
        resp = await api_client.get("/api/v1/accounts/")
        assert resp.status_code == 200
        ids = [item["id"] for item in resp.json()]
        assert created["id"] in ids

    async def test_the_list_says_when_an_account_was_last_used(
        self, api_client: AsyncClient
    ) -> None:
        """Covers: KAL-CSV-009"""
        used = await create_account(api_client, name="mBank PLN")
        await create_account(api_client, name="Gotówka")
        await _book(api_client, used["id"], "10.00", "2024-03-10")
        await _book(api_client, used["id"], "10.00", "2024-06-15")

        rows = (await api_client.get(URL)).json()
        assert {row["name"]: row["newest_transaction_date"] for row in rows} == {
            "mBank PLN": "2024-06-15",
            "Gotówka": None,
        }

    async def test_the_order_is_by_name_or_by_activity(self, api_client: AsyncClient) -> None:
        """Covers: KAL-ACC-014 — names by the Polish alphabet, in both orders."""
        ids = {
            name: (await create_account(api_client, name=name))["id"]
            for name in ("Zima", "Łódka", "Lato", "Żagle", "Mapa")
        }
        for name, day in {
            "Zima": "2024-01-01",
            "Mapa": "2024-05-01",
            "Łódka": "2024-05-01",
        }.items():
            await _book(api_client, ids[name], "1.00", day)

        async def names(query: str) -> list[str]:
            return [row["name"] for row in (await api_client.get(f"{URL}{query}")).json()]

        assert await names("") == ["Lato", "Łódka", "Mapa", "Zima", "Żagle"]
        assert await names("?order=name") == await names("")
        assert await names("?order=activity") == ["Lato", "Żagle", "Zima", "Łódka", "Mapa"]
        assert (await api_client.get(f"{URL}?order=balance")).status_code == 422

    async def test_more_accounts_do_not_take_more_queries(
        self, api_client: AsyncClient, session: AsyncSession
    ) -> None:
        statements: list[str] = []

        def record(*args: Any) -> None:
            statements.append(args[2])

        async def queries() -> int:
            statements.clear()
            assert (await api_client.get(URL)).status_code == 200
            return len(statements)

        await create_account(api_client)
        connection = (await session.connection()).sync_connection
        assert connection is not None
        event.listen(connection.engine, "before_cursor_execute", record)
        try:
            one = await queries()
            for n in range(5):
                account = await create_account(api_client, name=f"Konto {n}")
                await _book(api_client, account["id"], "1.00", "2024-01-01")
            assert (one > 0, await queries()) == (True, one)
        finally:
            event.remove(connection.engine, "before_cursor_execute", record)


class TestWhatMayBeSaved:
    @pytest.mark.parametrize("name", ["", "   "])
    async def test_a_blank_name_is_refused_at_its_field(
        self, api_client: AsyncClient, name: str
    ) -> None:
        """Covers: KAL-ACC-004"""
        refused = (422, "accounts.name_required", "name")
        assert _refusal(await api_client.post(URL, json={"name": name})) == refused
        created = await create_account(api_client)
        path = f"{URL}{created['id']}"
        assert _refusal(await api_client.put(path, json={"name": name})) == refused
        assert _refusal(await api_client.put(path, json={"name": None})) == refused
        assert [row["name"] for row in (await api_client.get(URL)).json()] == [created["name"]]

    async def test_a_long_name_is_refused_at_its_field(self, api_client: AsyncClient) -> None:
        refused = (422, "errors.field.too_long", "name")
        assert _refusal(await api_client.post(URL, json={"name": "x" * 101})) == refused
        path = f"{URL}{(await create_account(api_client))['id']}"
        assert _refusal(await api_client.put(path, json={"name": "x" * 101})) == refused
        padded = await api_client.put(path, json={"name": f" {'x' * 100} "})
        assert padded.json()["name"] == "x" * 100

    async def test_a_name_is_stripped_and_an_amount_rounded(self, api_client: AsyncClient) -> None:
        body = {"name": "  PKO Main ", "balance": "7.125"}
        created = (await api_client.post(URL, json=body)).json()
        assert (created["name"], created["balance"]) == ("PKO Main", "7.13")
        assert created["currency"] == "PLN"
        saved = await api_client.put(f"{URL}{created['id']}", json={"balance": "-10.126"})
        assert saved.json()["balance"] == "-10.13"

    @pytest.mark.parametrize(
        ("balance", "key"),
        [
            ("10000000000000.00", "errors.field.amount_too_large"),
            ("-10000000000000", "errors.field.amount_too_large"),
            ("9999999999999.995", "errors.field.amount_too_large"),
            ("1e9999999", "errors.field.amount_too_large"),
            ("1.234,50", "errors.field.number"),
            ("1,234", "errors.field.number"),
            ("", "errors.field.number"),
            ("NaN", "errors.field.number"),
        ],
    )
    async def test_a_balance_that_cannot_be_kept_is_refused_at_its_field(
        self, api_client: AsyncClient, balance: str, key: str
    ) -> None:
        """Covers: KAL-ACC-015"""
        body = {"name": "PKO Main", "balance": balance}
        assert _refusal(await api_client.post(URL, json=body)) == (422, key, "balance")
        assert (await api_client.get(URL)).json() == []

    async def test_the_largest_balance_fits_and_one_that_only_the_ledger_breaks_does_not(
        self, api_client: AsyncClient
    ) -> None:
        """The opening balance is what is stored: the balance minus the transactions."""
        created = await create_account(api_client, balance="9999999999999.99")
        path = f"{URL}{created['id']}"
        assert created["balance"] == "9999999999999.99"
        await _book(api_client, created["id"], "1.00", "2024-01-01")

        refused = await api_client.put(path, json={"balance": "9999999999999.99", "name": "Nowe"})
        assert _refusal(refused) == (422, "errors.field.amount_too_large", "balance")
        kept = (await api_client.get(path)).json()
        assert (kept["name"], kept["balance"]) == (created["name"], "9999999999998.99")

    async def test_an_institution_must_exist(self, api_client: AsyncClient) -> None:
        gone = (422, "errors.account.institution_gone", "institution_id")
        body = {"name": "PKO Main", "institution_id": 4711}
        assert _refusal(await api_client.post(URL, json=body)) == gone
        created = await create_account(api_client)
        path = f"{URL}{created['id']}"
        change = {"name": "Nowe", "institution_id": 4711}
        assert _refusal(await api_client.put(path, json=change)) == gone
        assert (await api_client.get(path)).json()["name"] == created["name"]
        for beyond in (0, 2**31):
            response = await api_client.put(path, json={"institution_id": beyond})
            assert response.status_code == 422

    async def test_null_clears_the_institution_and_nothing_else(
        self, api_client: AsyncClient
    ) -> None:
        bank = (await api_client.post("/api/v1/institutions/", json={"name": "Bank"})).json()
        body = {"name": "PKO", "type": "cash", "currency": "EUR", "institution_id": bank["id"]}
        created = (await api_client.post(URL, json=body)).json()
        assert created["institution_id"] == bank["id"]
        nulls = {"type": None, "currency": None, "balance": None, "institution_id": None}
        saved = (await api_client.put(f"{URL}{created['id']}", json=nulls)).json()
        assert (saved["type"], saved["currency"], saved["institution_id"]) == ("cash", "EUR", None)

    async def test_an_update_without_a_balance_keeps_what_was_booked_meanwhile(
        self, api_client: AsyncClient
    ) -> None:
        """Covers: KAL-ACC-012"""
        created = await create_account(api_client, balance="1000.00")
        await _book(api_client, created["id"], "50.00", "2024-01-01")
        response = await api_client.put(f"{URL}{created['id']}", json={"name": "PKO Personal"})
        assert Decimal(response.json()["balance"]) == Decimal("950.00")


class TestCreateAccount:
    async def test_create_returns_201_with_schema_fields(self, api_client: AsyncClient):
        """Covers: KAL-ACC-001"""
        resp = await api_client.post("/api/v1/accounts/", json=ACCOUNT_PAYLOAD)
        assert resp.status_code == 201
        body = resp.json()
        assert body["id"] is not None
        assert body["name"] == ACCOUNT_PAYLOAD["name"]
        assert body["type"] == ACCOUNT_PAYLOAD["type"]
        assert body["balance"] == ACCOUNT_PAYLOAD["balance"]
        assert body["currency"] == ACCOUNT_PAYLOAD["currency"]
        assert "created_at" in body
        assert "updated_at" in body

    async def test_create_missing_name_returns_422(self, api_client: AsyncClient):
        """Covers: KAL-ACC-004"""
        resp = await api_client.post(
            "/api/v1/accounts/", json={"type": "checking", "balance": "0.00"}
        )
        assert resp.status_code == 422


class TestGetAccount:
    async def test_get_by_id_returns_200(self, api_client: AsyncClient):
        created = await create_account(api_client)
        resp = await api_client.get(f"/api/v1/accounts/{created['id']}")
        assert resp.status_code == 200
        assert resp.json()["id"] == created["id"]

    async def test_get_nonexistent_returns_404(self, api_client: AsyncClient):
        resp = await api_client.get("/api/v1/accounts/999")
        assert resp.status_code == 404
        assert resp.json()["error"]["message"] == "Account not found"

    async def test_get_invalid_id_returns_422(self, api_client: AsyncClient):
        resp = await api_client.get("/api/v1/accounts/not-an-id")
        assert resp.status_code == 422


class TestUpdateAccount:
    async def test_update_returns_200(self, api_client: AsyncClient):
        """Covers: KAL-ACC-002"""
        created = await create_account(api_client)
        resp = await api_client.put(
            f"/api/v1/accounts/{created['id']}", json={"name": "Updated Name"}
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Name"

    async def test_update_empty_name_returns_422(self, api_client: AsyncClient):
        created = await create_account(api_client)
        resp = await api_client.put(f"/api/v1/accounts/{created['id']}", json={"name": ""})
        assert resp.status_code == 422

    async def test_update_nonexistent_returns_404(self, api_client: AsyncClient):
        resp = await api_client.put("/api/v1/accounts/999", json={"name": "Ghost"})
        assert resp.status_code == 404
        assert resp.json()["error"]["message"] == "Account not found"
        assert resp.json()["error"]["message_key"] == "errors.account.not_found"


class TestDeleteAccount:
    async def test_delete_returns_204(self, api_client: AsyncClient):
        """Covers: KAL-ACC-003"""
        created = await create_account(api_client)
        resp = await api_client.delete(f"/api/v1/accounts/{created['id']}")
        assert resp.status_code == 204
        assert resp.content == b""

    async def test_delete_nonexistent_returns_404(self, api_client: AsyncClient):
        resp = await api_client.delete("/api/v1/accounts/999")
        assert resp.status_code == 404
        assert resp.json()["error"]["message"] == "Account not found"

    async def test_delete_invalid_id_returns_422(self, api_client: AsyncClient):
        resp = await api_client.delete("/api/v1/accounts/not-an-id")
        assert resp.status_code == 422
