# SPDX-License-Identifier: AGPL-3.0-or-later
"""The ledger CSV writes no cell a spreadsheet would run as a formula.

Covers: KAL-SEC-007

Names, descriptions and amounts are the literals of KAL-SEC-007.
"""

from __future__ import annotations

from httpx import AsyncClient

from tests.integration.conftest import create_account, create_category, create_payee

TX = "/api/v1/transactions"


async def test_ledger_export_neutralises_formula_cells(api_client: AsyncClient) -> None:
    """Covers: KAL-SEC-007"""
    account = await create_account(api_client, name="@Konto", balance="0.00", currency="PLN")
    category = await create_category(api_client, name="-Opłaty", type="expense")
    payee = await create_payee(api_client, name="+Sklep")
    tag = await api_client.post("/api/v1/tags/", json={"name": "@pilne", "color": "#2E7D32"})
    assert tag.status_code == 201, tag.text
    year_tags = []
    for name in ("2026", "=1+1"):
        resp = await api_client.post("/api/v1/tags/", json={"name": name, "color": "#2E7D32"})
        assert resp.status_code == 201, resp.text
        year_tags.append(resp.json()["id"])
    rows = [
        {
            "account_id": account["id"],
            "category_id": category["id"],
            "payee_id": payee["id"],
            "tag_ids": [tag.json()["id"]],
            "amount": "12.50",
            "type": "expense",
            "date": "2026-11-03",
            "description": "=HYPERLINK(1)",
        },
        {
            "account_id": account["id"],
            "category_id": category["id"],
            "amount": "7.00",
            "type": "expense",
            "date": "2026-11-04",
            "description": "-12.50",
        },
        {
            "account_id": account["id"],
            "category_id": category["id"],
            "tag_ids": year_tags,
            "amount": "3.00",
            "type": "expense",
            "date": "2026-11-05",
            "description": "x;=HYPERLINK(1)",
        },
    ]
    for row in rows:
        resp = await api_client.post(f"{TX}/", json=row)
        assert resp.status_code == 201, resp.text

    resp = await api_client.get(f"{TX}/export")

    assert resp.status_code == 200, resp.text
    lines = resp.text.splitlines()
    assert lines[1] == (
        "2026-11-03,expense,12.50,PLN,'@Konto,'-Opłaty,'+Sklep,'=HYPERLINK(1),'@pilne,false"
    )
    assert lines[2] == "2026-11-04,expense,7.00,PLN,'@Konto,'-Opłaty,,-12.50,,false"
    assert lines[3] == (
        "2026-11-05,expense,3.00,PLN,'@Konto,'-Opłaty,,x;'=HYPERLINK(1),2026;'=1+1,false"
    )
