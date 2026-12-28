# SPDX-License-Identifier: AGPL-3.0-or-later
"""How full a reservoir is, and how wide: ``kaleta.core.reservoir``, and its motion budget.

Covers: KAL-RSV-002, KAL-RSV-003, KAL-RSV-004 — the pure half of each: a fund
at its target is full, an overfunded one in the overflow state, and a fund with
no target or no backing account degrades to the empty state without dividing by
zero. The e2e tests in ``tests/e2e/test_reserve_funds.py`` check the same states
on the page; ``web/tests/reservoir.test.ts`` checks the drawing.
"""

from __future__ import annotations

from decimal import Decimal

from kaleta.core.reservoir import MIN_WIDTH_RATIO, ReservoirLevel, ReservoirState, width_ratio
from kaleta.views import theme


class TestReservoirLevel:
    def test_half_full(self) -> None:
        level = ReservoirLevel.of(Decimal("1500.00"), Decimal("3000.00"))
        assert level == ReservoirLevel(ReservoirState.PARTIAL, 50, Decimal("0.50"))

    def test_at_target_is_full(self) -> None:
        """Covers: KAL-RSV-002"""
        level = ReservoirLevel.of(Decimal("3000.00"), Decimal("3000.00"))
        assert level.state is ReservoirState.FULL
        assert level.percent == 100
        assert level.fill == Decimal("1")

    def test_over_target_overflows_but_draws_no_higher_than_full(self) -> None:
        """Covers: KAL-RSV-003"""
        level = ReservoirLevel.of(Decimal("3900.00"), Decimal("3000.00"))
        assert level.state is ReservoirState.OVERFLOW
        assert level.percent == 130
        assert level.fill == Decimal("1")

    def test_nothing_saved_is_empty(self) -> None:
        level = ReservoirLevel.of(Decimal("0.00"), Decimal("3000.00"))
        assert level == ReservoirLevel(ReservoirState.EMPTY, 0, Decimal("0"))

    def test_a_negative_balance_draws_nothing_but_keeps_its_percent(self) -> None:
        # The bar layout prints the same negative percentage.
        level = ReservoirLevel.of(Decimal("-300.00"), Decimal("3000.00"))
        assert level.state is ReservoirState.EMPTY
        assert level.percent == -10
        assert level.fill == Decimal("0")

    def test_zero_target_degrades_instead_of_dividing_by_zero(self) -> None:
        """Covers: KAL-RSV-004"""
        level = ReservoirLevel.of(Decimal("500.00"), Decimal("0"))
        assert level == ReservoirLevel(ReservoirState.UNAVAILABLE, 0, Decimal("0"))

    def test_no_backing_account_degrades(self) -> None:
        """Covers: KAL-RSV-004"""
        level = ReservoirLevel.of(Decimal("0.00"), Decimal("3000.00"), available=False)
        assert level.state is ReservoirState.UNAVAILABLE

    def test_percent_rounds_like_the_bar_label(self) -> None:
        # Service: (balance / target).quantize(0.01); bar: round(pct * 100).
        level = ReservoirLevel.of(Decimal("1234.56"), Decimal("4000.00"))
        assert level.percent == 31
        assert level.fill == Decimal("0.31")


class TestWidthRatio:
    def test_the_largest_target_is_full_width(self) -> None:
        assert width_ratio(Decimal("15600"), Decimal("15600")) == Decimal("1")

    def test_width_is_linear_in_the_target(self) -> None:
        assert width_ratio(Decimal("7800"), Decimal("15600")) == Decimal("0.5")

    def test_a_small_fund_is_floored_so_it_stays_legible(self) -> None:
        assert width_ratio(Decimal("300"), Decimal("15600")) == MIN_WIDTH_RATIO

    def test_a_zero_target_gets_the_floor(self) -> None:
        assert width_ratio(Decimal("0"), Decimal("15600")) == MIN_WIDTH_RATIO

    def test_no_positive_target_anywhere_means_full_width(self) -> None:
        assert width_ratio(Decimal("0"), Decimal("0")) == Decimal("1")


class TestMotionBudget:
    """The wave must hold still under reduced motion and in a hidden tab."""

    def test_reduced_motion_stops_the_wave(self) -> None:
        assert (
            "@media (prefers-reduced-motion: reduce){.k-reservoir__wave{animation:none}}"
            in theme.BASE_CSS
        )

    def test_hidden_tab_pauses_the_wave(self) -> None:
        assert ".k-tab-hidden .k-reservoir__wave{animation-play-state:paused}" in theme.BASE_CSS

    def test_reservoir_tokens_exist_in_both_modes(self) -> None:
        root = theme.BASE_CSS[theme.BASE_CSS.index(":root{") :]
        dark = theme.BASE_CSS[theme.BASE_CSS.index(".body--dark{") :]
        for token in ("--k-reservoir-water", "--k-reservoir-wave", "--k-reservoir-basin"):
            assert f"{token}:" in root[: root.index("}")], token
            assert f"{token}:" in dark[: dark.index("}")], token
