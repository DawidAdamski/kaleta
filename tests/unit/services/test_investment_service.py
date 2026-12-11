# SPDX-License-Identifier: AGPL-3.0-or-later
"""HoldingPosition: what a holding amounts to on a day, from its purchases and prices."""

from __future__ import annotations

import datetime
from decimal import Decimal

from kaleta.models.holding import Holding, HoldingPurchase, HoldingValuation
from kaleta.services.investment_service import (
    HoldingPosition,
    HoldingSnapshot,
    InvestmentService,
)

JAN = datetime.date(2026, 1, 10)
FEB = datetime.date(2026, 2, 10)
MAR = datetime.date(2026, 3, 10)


def _buy(day: datetime.date, units: str, price: str, pid: int) -> HoldingPurchase:
    return HoldingPurchase(
        id=pid, purchased_on=day, units=Decimal(units), unit_price=Decimal(price)
    )


def _price(day: datetime.date, price: str) -> HoldingValuation:
    return HoldingValuation(valued_on=day, unit_price=Decimal(price))


class TestHoldingPosition:
    def test_cost_basis_is_units_times_price_over_every_purchase(self) -> None:
        position = HoldingPosition.on(
            MAR, [_buy(JAN, "10", "420.00", 1), _buy(FEB, "2.5", "400.00", 2)], []
        )
        assert position.units == Decimal("12.5")
        assert position.cost_basis == Decimal("5200.00")

    def test_without_a_valuation_the_last_purchase_price_values_it(self) -> None:
        position = HoldingPosition.on(
            MAR, [_buy(JAN, "10", "420.00", 1), _buy(FEB, "10", "440.00", 2)], []
        )
        assert position.unit_price == Decimal("440.00")
        assert position.value == Decimal("8800.00")
        assert position.gain == Decimal("200.00")

    def test_the_latest_valuation_up_to_the_day_wins(self) -> None:
        purchases = [_buy(JAN, "10", "420.00", 1)]
        prices = [_price(MAR, "450.00"), _price(FEB, "400.00")]

        assert HoldingPosition.on(FEB, purchases, prices).value == Decimal("4000.00")
        assert HoldingPosition.on(MAR, purchases, prices).value == Decimal("4500.00")
        assert HoldingPosition.on(MAR, purchases, prices).gain_pct == Decimal("7.14")

    def test_purchases_after_the_day_do_not_count_yet(self) -> None:
        position = HoldingPosition.on(JAN, [_buy(FEB, "10", "420.00", 1)], [])
        assert position.units == Decimal("0")
        assert position.cost_basis == Decimal("0.00")
        assert position.value == Decimal("0.00")
        assert position.gain_pct is None

    def test_a_loss_is_a_negative_gain(self) -> None:
        position = HoldingPosition.on(MAR, [_buy(JAN, "4", "100.00", 1)], [_price(FEB, "75.00")])
        assert position.gain == Decimal("-100.00")
        assert position.gain_pct == Decimal("-25.00")

    def test_value_rounds_to_the_grosz(self) -> None:
        position = HoldingPosition.on(MAR, [_buy(JAN, "0.333", "10.005", 1)], [])
        assert position.value == Decimal("3.33")


class TestTotalsByCurrency:
    @staticmethod
    def _snap(currency: str, value_price: str, *, archived: bool = False) -> HoldingSnapshot:
        holding = Holding(name="x", currency=currency, archived=archived)
        return HoldingSnapshot(
            holding=holding,
            position=HoldingPosition(
                units=Decimal("10"), cost_basis=Decimal("1000.00"), unit_price=Decimal(value_price)
            ),
        )

    def test_currencies_are_added_up_apart_and_archived_left_out(self) -> None:
        totals = InvestmentService.totals_by_currency(
            [
                self._snap("PLN", "120"),
                self._snap("EUR", "90"),
                self._snap("PLN", "110"),
                self._snap("PLN", "500", archived=True),
            ]
        )
        assert [(t.currency, t.value, t.cost_basis, t.gain) for t in totals] == [
            ("EUR", Decimal("900.00"), Decimal("1000.00"), Decimal("-100.00")),
            ("PLN", Decimal("2300.00"), Decimal("2000.00"), Decimal("300.00")),
        ]

    def test_nothing_held_means_no_totals(self) -> None:
        assert InvestmentService.totals_by_currency([self._snap("PLN", "1", archived=True)]) == []
