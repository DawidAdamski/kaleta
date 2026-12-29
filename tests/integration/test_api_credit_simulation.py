# SPDX-License-Identifier: AGPL-3.0-or-later
"""``POST /api/v1/credit/simulation``: the Credit Calculator's loan, month by month.

Covers: KAL-CRD-001, KAL-CRD-005, KAL-CRD-007, KAL-CRD-008

Amounts are the literals of the KAL-CRD scenarios. Nothing is saved.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

URL = "/api/v1/credit/simulation"


async def _simulate(client: AsyncClient, **body: Any) -> dict[str, Any]:
    response = await client.post(URL, json={"start": "2026-12-01", **body})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


async def test_a_consumer_loan_with_equal_installments(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-001"""
    loan = await _simulate(api_client, principal="30000", annual_rate="9.5", term_months=36)
    assert (loan["kind"], loan["monthly_payment"]) == ("equal", "960.99")
    assert (loan["total_interest"], loan["total_cost"]) == ("4595.58", "34595.64")
    assert loan["term"] == {"years": 3, "months": 0}
    assert len(loan["schedule"]) == 36
    assert loan["schedule"][0] == {
        "month": 1,
        "date": "2026-12-01",
        "payment": "960.99",
        "principal": "723.49",
        "interest": "237.50",
        "extra": "0.00",
        "balance": "29276.51",
    }
    assert loan["overpayment"] is None


async def test_an_overpayment_and_what_it_saves(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-005"""
    loan = await _simulate(
        api_client, principal="500000", annual_rate="6.5", term_months=360, extra_payment="500"
    )
    saved = loan["overpayment"]
    assert (saved["interest_saved"], saved["months_saved"]) == ("225191.78", 110)
    assert saved["time_saved"] == {"years": 9, "months": 2}
    assert len(saved["schedule"]) == 250
    assert len(loan["schedule"]) == 360


async def test_a_loan_at_zero_percent(api_client: AsyncClient) -> None:
    """Covers: KAL-CRD-008"""
    loan = await _simulate(api_client, principal="12000", annual_rate="0", term_months=12)
    assert (loan["monthly_payment"], loan["total_interest"]) == ("1000.00", "0.00")


@pytest.mark.parametrize(
    ("body", "field", "key"),
    [
        ({"principal": ""}, "principal", "errors.field.number"),
        ({"principal": "0"}, "principal", "credit_calculator.err_amount_required"),
        ({"annual_rate": "50.5"}, "annual_rate", "credit_calculator.err_rate_range"),
        ({"term_months": 601}, "term_months", "credit_calculator.err_term_range"),
        ({"extra_payment": "-5"}, "extra_payment", "errors.field.at_least"),
        ({"kind": "balloon"}, "kind", None),
    ],
)
async def test_a_refusal_names_its_field(
    api_client: AsyncClient, body: dict[str, Any], field: str, key: str | None
) -> None:
    """Covers: KAL-CRD-007"""
    valid = {"principal": "30000", "annual_rate": "9.5", "term_months": 36}
    response = await api_client.post(URL, json={**valid, **body})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error.get("field") == field
    assert error.get("message_key") == key


async def test_nobody_works_out_a_loan_without_signing_in(
    api_client_unauth: AsyncClient,
) -> None:
    response = await api_client_unauth.post(
        URL, json={"principal": "1000", "annual_rate": "5", "term_months": 12}
    )
    assert response.status_code == 401
