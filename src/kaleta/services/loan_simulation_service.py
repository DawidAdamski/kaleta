# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Credit Calculator's arithmetic: a loan month by month, in ``Decimal``.

It follows the NiceGUI page it replaces, which worked in floats: the balance and
each month's interest keep every digit, and only what a month shows is rounded to
the grosz (half up). The totals add up those rounded months. A monthly overpayment
never pays more than is left, and a schedule stops once nothing is left.
"""

from __future__ import annotations

import datetime
from decimal import ROUND_HALF_UP, Decimal

from kaleta.schemas.loan_simulation import (
    InstallmentKind,
    LoanSimulation,
    LoanSimulationRequest,
    LoanTerm,
    OverpaymentSavings,
    SimulatedMonth,
)

_CENT = Decimal("0.01")
#: Less than half a grosz left is nothing left.
_PAID_OFF = Decimal("0.005")
_ZERO = Decimal("0")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP) + 0


def _next_month(day: datetime.date) -> datetime.date:
    if day.month == 12:
        return day.replace(year=day.year + 1, month=1)
    return day.replace(month=day.month + 1)


class LoanSimulationService:
    """Works out a loan the member describes; it reads and saves nothing."""

    def simulate(
        self, request: LoanSimulationRequest, *, today: datetime.date | None = None
    ) -> LoanSimulation:
        start = (request.start or today or datetime.date.today()).replace(day=1)
        schedule = self.schedule(request, start=start, extra=_ZERO)
        total_interest = sum((row.interest for row in schedule), _ZERO)
        overpayment = None
        if request.extra_payment > 0:
            overpaid = self.schedule(request, start=start, extra=request.extra_payment)
            months_saved = len(schedule) - len(overpaid)
            overpayment = OverpaymentSavings(
                interest_saved=total_interest - sum((row.interest for row in overpaid), _ZERO),
                months_saved=months_saved,
                time_saved=LoanTerm.of(months_saved),
                schedule=overpaid,
            )
        equal = request.kind is InstallmentKind.EQUAL
        rate = self._monthly_rate(request)
        return LoanSimulation(
            kind=request.kind,
            monthly_payment=(
                _cents(self._annuity(request.principal, rate, request.term_months))
                if equal
                else None
            ),
            first_payment=schedule[0].payment,
            last_payment=schedule[-1].payment,
            total_interest=total_interest,
            total_cost=sum((row.payment for row in schedule), _ZERO),
            term=LoanTerm.of(len(schedule)),
            schedule=schedule,
            overpayment=overpayment,
        )

    def schedule(
        self, request: LoanSimulationRequest, *, start: datetime.date, extra: Decimal
    ) -> list[SimulatedMonth]:
        """The months until the loan is paid, ``extra`` paid on top of each but the last."""
        if request.kind is InstallmentKind.DECREASING:
            return self._decreasing(request, start=start, extra=extra)
        return self._equal(request, start=start, extra=extra)

    @staticmethod
    def _monthly_rate(request: LoanSimulationRequest) -> Decimal:
        return request.annual_rate / Decimal(100) / Decimal(12)

    @staticmethod
    def _annuity(principal: Decimal, rate: Decimal, months: int) -> Decimal:
        """The installment that pays ``principal`` in ``months``, unrounded."""
        if rate == 0:
            return principal / Decimal(months)
        factor = (1 + rate) ** months
        return principal * rate * factor / (factor - 1)

    def _equal(
        self, request: LoanSimulationRequest, *, start: datetime.date, extra: Decimal
    ) -> list[SimulatedMonth]:
        rate = self._monthly_rate(request)
        payment = self._annuity(request.principal, rate, request.term_months)
        rows: list[SimulatedMonth] = []
        balance = request.principal
        date = start
        for month in range(1, request.term_months + 1):
            if balance < _PAID_OFF:
                break
            interest = balance * rate
            principal_part = max(payment - interest, _ZERO)
            if principal_part >= balance:
                # The last payment is only what is left, with its interest.
                rows.append(
                    _month(month, date, balance + interest, balance, interest, _ZERO, _ZERO)
                )
                break
            remaining = balance - principal_part
            extra_applied = min(extra, remaining)
            balance = remaining - extra_applied
            rows.append(
                _month(month, date, payment, principal_part, interest, extra_applied, balance)
            )
            date = _next_month(date)
        return rows

    def _decreasing(
        self, request: LoanSimulationRequest, *, start: datetime.date, extra: Decimal
    ) -> list[SimulatedMonth]:
        rate = self._monthly_rate(request)
        fixed_principal = request.principal / Decimal(request.term_months)
        rows: list[SimulatedMonth] = []
        balance = request.principal
        date = start
        for month in range(1, request.term_months + 1):
            if balance < _PAID_OFF:
                break
            interest = balance * rate
            principal_part = min(fixed_principal, balance)
            remaining = balance - principal_part
            extra_applied = min(extra, remaining)
            balance = remaining - extra_applied
            rows.append(
                _month(
                    month,
                    date,
                    principal_part + interest,
                    principal_part,
                    interest,
                    extra_applied,
                    balance,
                )
            )
            date = _next_month(date)
        return rows


def _month(
    month: int,
    date: datetime.date,
    payment: Decimal,
    principal: Decimal,
    interest: Decimal,
    extra: Decimal,
    balance: Decimal,
) -> SimulatedMonth:
    return SimulatedMonth(
        month=month,
        date=date,
        payment=_cents(payment),
        principal=_cents(principal),
        interest=_cents(interest),
        extra=_cents(extra),
        balance=_cents(balance),
    )
