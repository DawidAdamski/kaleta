# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rules of a dashboard layout, without storage (``DashboardLayout``)."""

from __future__ import annotations

import pytest

from kaleta.schemas.dashboard import DashboardWidgetId
from kaleta.services.dashboard_layout_service import (
    DEFAULT_WIDGETS,
    MERGED_KPI_FOR_LEGACY,
    WIDGETS,
    Band,
    DashboardLayout,
)

LEGACY = tuple(MERGED_KPI_FOR_LEGACY)


def _ids(layout: list[dict[str, object]]) -> list[object]:
    return [entry["id"] for entry in layout]


def test_the_api_knows_every_widget_of_the_catalogue() -> None:
    assert {widget.value for widget in DashboardWidgetId} == set(WIDGETS)


def test_every_default_size_is_an_allowed_one_and_every_default_widget_exists() -> None:
    for spec in WIDGETS.values():
        assert spec.default_size in spec.allowed_sizes
    assert all(
        widget_id in WIDGETS and not WIDGETS[widget_id].legacy for widget_id in DEFAULT_WIDGETS
    )


class TestClean:
    def test_unknown_ids_and_second_copies_are_left_out(self) -> None:
        layout = DashboardLayout.clean(
            [{"id": "nope"}, {"id": "ytd_summary"}, {"id": "ytd_summary", "cols": 4, "rows": 2}, 7]
        )

        assert layout == [{"id": "ytd_summary", "cols": 2, "rows": 2}]

    @pytest.mark.parametrize("size", [(1, 1), (None, None), ("4", "2"), (True, 2)])
    def test_a_size_not_on_offer_is_the_default(self, size: tuple[object, object]) -> None:
        cols, rows = size
        layout = DashboardLayout.clean([{"id": "cashflow_chart", "cols": cols, "rows": rows}])

        assert layout == [{"id": "cashflow_chart", "cols": 4, "rows": 2}]


class TestLegacyKpis:
    """Covers: KAL-DSH-004"""

    def test_seven_kpis_become_the_two_cards_where_the_first_stood(self) -> None:
        stored = [
            {"id": "cashflow_chart", "cols": 4, "rows": 2},
            *({"id": widget_id, "cols": 2, "rows": 1} for widget_id in LEGACY),
            {"id": "recent_transactions", "cols": 4, "rows": 2},
        ]

        layout = DashboardLayout.resolve(stored)

        assert _ids(layout) == [
            "cashflow_chart",
            "balance_card",
            "month_card",
            "recent_transactions",
        ]
        assert DashboardLayout.resolve(layout) == layout

    def test_only_month_tiles_bring_back_only_the_month_card(self) -> None:
        stored = [
            {"id": "month_net", "cols": 2, "rows": 1},
            {"id": "net_worth", "cols": 1, "rows": 1},
        ]

        assert DashboardLayout.resolve(stored) == [{"id": "month_card", "cols": 2, "rows": 2}]

    def test_a_card_already_there_is_not_added_again(self) -> None:
        stored = [{"id": "balance_card"}, {"id": "total_balance", "cols": 2, "rows": 1}]

        assert _ids(DashboardLayout.resolve(stored)) == ["balance_card"]

    def test_legacy_widgets_are_not_offered(self) -> None:
        assert set(LEGACY).isdisjoint(DashboardLayout.selectable())


class TestResolve:
    @pytest.mark.parametrize("stored", [None, [], "broken", [{"id": "gone"}]])
    def test_nothing_usable_is_the_default_dashboard(self, stored: object) -> None:
        assert DashboardLayout.resolve(stored) == DashboardLayout.default()

    def test_an_id_only_list_is_read_at_default_sizes(self) -> None:
        assert DashboardLayout.from_widget_ids(["ytd_summary", "gone", 3]) == [
            {"id": "ytd_summary", "cols": 2, "rows": 2}
        ]


class TestResetKeepEnabled:
    """Covers: KAL-DSH-001, KAL-DSH-003"""

    def test_canonical_order_first_then_the_extras_in_their_order(self) -> None:
        layout = DashboardLayout.reset_keep_enabled(
            [
                "credit_utilization",
                "net_worth_trend",
                "safe_to_spend",
                "balance_card",
                "total_balance",
            ]
        )

        assert _ids(layout) == [
            "balance_card",
            "net_worth_trend",
            "credit_utilization",
            "safe_to_spend",
        ]

    def test_nothing_enabled_is_nothing(self) -> None:
        assert DashboardLayout.reset_keep_enabled([]) == []


class TestPhoneBands:
    """Covers: KAL-DSH-007"""

    def test_the_hero_leads_once_and_legacy_widgets_have_no_band(self) -> None:
        bands = DashboardLayout.phone_bands(
            [
                {"id": "recent_transactions"},
                {"id": "total_balance"},
                {"id": "wizard_actions"},
                {"id": "safe_to_spend"},
            ]
        )

        assert bands == [
            (Band.NOW, ["wizard_actions", "safe_to_spend"]),
            (Band.WATCH, []),
            (Band.LATEST, ["recent_transactions"]),
        ]

    def test_a_layout_without_the_hero_gets_it_first(self) -> None:
        bands = DashboardLayout.phone_bands([{"id": "quick_actions"}, {"id": "ytd_summary"}])

        assert bands[0] == (Band.NOW, ["safe_to_spend", "quick_actions"])
        assert bands[1] == (Band.MONTH, ["ytd_summary"])
