# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Credit Calculator's arithmetic, against the figures the NiceGUI page showed.

The expected amounts are literals read off the old page (and pinned in
``tests/e2e/test_credit_calculator.py``); none is computed here.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from kaleta.schemas.loan_simulation import LoanSimulationRequest, LoanTerm
from kaleta.services.loan_simulation_service import LoanSimulationService

START = datetime.date(2026, 12, 1)


def _request(**body: object) -> LoanSimulationRequest:
    return LoanSimulationRequest.model_validate({"start": START, **body})


def test_equal_installments_of_a_consumer_loan() -> None:
    result = LoanSimulationService().simulate(
        _request(principal="30000", annual_rate="9.5", term_months=36)
    )
    assert result.monthly_payment == Decimal("960.99")
    assert (result.first_payment, result.last_payment) == (Decimal("960.99"), Decimal("960.99"))
    assert result.total_interest == Decimal("4595.58")
    # Each month's payment rounded, then added up.
    assert result.total_cost == Decimal("34595.64")
    assert result.term == LoanTerm(years=3, months=0)
    assert len(result.schedule) == 36
    first, last = result.schedule[0], result.schedule[-1]
    assert (first.month, first.date) == (1, START)
    assert (first.principal, first.interest, first.balance) == (
        Decimal("723.49"),
        Decimal("237.50"),
        Decimal("29276.51"),
    )
    assert (last.month, last.date) == (36, datetime.date(2029, 11, 1))
    assert (last.principal, last.interest, last.balance) == (
        Decimal("953.44"),
        Decimal("7.55"),
        Decimal("0.00"),
    )
    assert result.overpayment is None


def test_decreasing_installments() -> None:
    result = LoanSimulationService().simulate(
        _request(kind="decreasing", principal="100000", annual_rate="8.0", term_months=120)
    )
    assert result.monthly_payment is None
    assert (result.first_payment, result.last_payment) == (Decimal("1500.00"), Decimal("838.89"))
    assert result.total_interest == Decimal("40333.34")
    assert result.total_cost == Decimal("140333.33")
    assert result.term == LoanTerm(years=10, months=0)


def test_a_monthly_overpayment_and_what_it_saves() -> None:
    result = LoanSimulationService().simulate(
        _request(principal="500000", annual_rate="6.5", term_months=360, extra_payment="500")
    )
    assert result.total_interest == Decimal("637722.28")
    assert result.term == LoanTerm(years=30, months=0)
    saved = result.overpayment
    assert saved is not None
    assert saved.interest_saved == Decimal("225191.78")
    assert (saved.months_saved, saved.time_saved) == (110, LoanTerm(years=9, months=2))
    assert len(saved.schedule) == 250
    assert (saved.schedule[0].extra, saved.schedule[0].balance) == (
        Decimal("500.00"),
        Decimal("499047.99"),
    )
    last = saved.schedule[-1]
    assert (last.payment, last.extra, last.balance) == (
        Decimal("1105.81"),
        Decimal("0.00"),
        Decimal("0.00"),
    )


def test_the_last_overpayment_is_only_what_is_left() -> None:
    result = LoanSimulationService().simulate(
        _request(
            kind="decreasing",
            principal="12000",
            annual_rate="6",
            term_months=12,
            extra_payment="5500",
        )
    )
    saved = result.overpayment
    assert saved is not None
    assert [(m.payment, m.extra, m.balance) for m in saved.schedule] == [
        (Decimal("1060.00"), Decimal("5500.00"), Decimal("5500.00")),
        (Decimal("1027.50"), Decimal("4500.00"), Decimal("0.00")),
    ]
    assert (saved.interest_saved, saved.months_saved) == (Decimal("302.50"), 10)
    assert saved.time_saved == LoanTerm(years=0, months=10)


@pytest.mark.parametrize("kind", ["equal", "decreasing"])
def test_a_loan_at_zero_percent_is_split_evenly(kind: str) -> None:
    result = LoanSimulationService().simulate(
        _request(kind=kind, principal="12000", annual_rate="0", term_months=12)
    )
    assert {m.payment for m in result.schedule} == {Decimal("1000.00")}
    assert result.total_interest == Decimal("0.00")
    assert result.total_cost == Decimal("12000.00")
    assert result.schedule[-1].balance == Decimal("0.00")


def test_six_hundred_months_at_the_highest_rate() -> None:
    result = LoanSimulationService().simulate(
        _request(principal="1000000", annual_rate="50", term_months=600)
    )
    assert len(result.schedule) == 600
    assert result.schedule[-1].balance == Decimal("0.00")
    assert result.term == LoanTerm(years=50, months=0)


def test_the_schedule_starts_this_month_without_a_start() -> None:
    request = LoanSimulationRequest(
        principal=Decimal("1200"), annual_rate=Decimal("0"), term_months=2
    )
    result = LoanSimulationService().simulate(request, today=datetime.date(2027, 12, 31))
    assert [m.date for m in result.schedule] == [
        datetime.date(2027, 12, 1),
        datetime.date(2028, 1, 1),
    ]


@pytest.mark.parametrize(
    ("body", "field", "key"),
    [
        ({"principal": "0"}, "principal", "credit_calculator.err_amount_required"),
        ({"annual_rate": "-0.01"}, "annual_rate", "credit_calculator.err_rate_range"),
        ({"annual_rate": "50.01"}, "annual_rate", "credit_calculator.err_rate_range"),
        ({"term_months": 0}, "term_months", "credit_calculator.err_term_range"),
        ({"term_months": 601}, "term_months", "credit_calculator.err_term_range"),
        ({"extra_payment": "-1"}, "extra_payment", "errors.field.at_least"),
    ],
)
def test_what_the_request_refuses(body: dict[str, object], field: str, key: str) -> None:
    valid: dict[str, object] = {"principal": "1000", "annual_rate": "5", "term_months": 12}
    with pytest.raises(ValidationError) as refused:
        LoanSimulationRequest.model_validate({**valid, **body})
    (error,) = refused.value.errors()
    assert error["loc"] == (field,)
    assert (error.get("ctx") or {}).get("message_key") == key
