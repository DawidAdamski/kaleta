# SPDX-License-Identifier: AGPL-3.0-or-later
"""The import preview groups its figures the way the restyle writes them."""

from __future__ import annotations

from kaleta.views.import_view.preview_section import space_amounts


class TestSpaceAmounts:
    """The service writes Python's comma, because the API reads it too; the
    preview puts its own grouping on at the point it is drawn."""

    def test_a_row_figure_and_its_group_net_are_both_spaced(self) -> None:
        rows = [{"amount": "-2,400.00", "sep_net": "+9,111.26"}]

        assert space_amounts(rows) == [{"amount": "-2 400.00", "sep_net": "+9 111.26"}]

    def test_a_figure_under_a_thousand_is_left_alone(self) -> None:
        assert space_amounts([{"amount": "-49.00"}]) == [{"amount": "-49.00"}]

    def test_a_row_with_no_figures_survives(self) -> None:
        assert space_amounts([{"sep_label": "Week 39"}]) == [{"sep_label": "Week 39"}]
