# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dashboard's widget catalogue and a member's layout of it.

A layout is an ordered list of ``{id, cols, rows}``: which widgets the member
shows on the desktop grid, in what order and at what size. The catalogue says
which widgets exist, the sizes each may take and where it goes on a phone. Both
used to live in the NiceGUI view (``views/dashboard_widgets/registry.py`` and
``layout.py``); the rules are the same, written once, here.

The layout is kept per member in ``member_preferences``, so it follows the member
to another browser. Nothing here knows about pixels: the page draws the grid,
the server says what is in it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from kaleta.exceptions import ValidationError
from kaleta.services.member_preference_service import MemberPreferenceService

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

__all__ = [
    "BAND_ORDER",
    "DEFAULT_WIDGETS",
    "HERO_WIDGET",
    "LAYOUT_KEY",
    "LEGACY_WIDGETS_KEY",
    "WIDGETS",
    "Band",
    "DashboardLayout",
    "DashboardLayoutService",
    "LayoutRow",
    "WidgetSpec",
]

#: The member preference that holds the layout, under the key NiceGUI used.
LAYOUT_KEY = "dashboard_layout"
#: The id-only list a release before sizes stored; read once, by the carry-over.
LEGACY_WIDGETS_KEY = "dashboard_widgets"

#: ``(cols, rows)`` on the 4-column grid.
WidgetSize = tuple[int, int]
#: One row of a layout, as it is stored and sent: ``{"id", "cols", "rows"}``.
LayoutRow = dict[str, Any]


class Band(StrEnum):
    """The four stacked bands of the phone dashboard (artboard ``1f``).

    What is happening now, how the month is going, the slow figures one only
    watches, and the latest rows, which are a log and belong under the rest.
    """

    NOW = "now"
    MONTH = "month"
    WATCH = "watch"
    LATEST = "latest"


#: Band order on the page, top to bottom, with the i18n key of each heading.
BAND_ORDER: tuple[tuple[Band, str], ...] = (
    (Band.NOW, "dashboard.band_now"),
    (Band.MONTH, "dashboard.band_month"),
    (Band.WATCH, "dashboard.band_watch"),
    (Band.LATEST, "dashboard.band_latest"),
)


@dataclass(frozen=True, slots=True)
class WidgetSpec:
    """One widget of the catalogue."""

    id: str
    title_key: str
    icon: str
    default_size: WidgetSize
    allowed_sizes: tuple[WidgetSize, ...]
    #: Superseded by a merged card: kept so an old layout naming it reads, never
    #: drawn and never offered (``DashboardLayout.migrate_legacy_kpis``).
    legacy: bool = False
    #: Where it goes on a phone. Nothing is in ``WATCH``: that band is four
    #: figures in plain type, not cards.
    band: Band = Band.MONTH


def _spec(
    widget_id: str,
    icon: str,
    default_size: WidgetSize,
    allowed_sizes: tuple[WidgetSize, ...],
    *,
    legacy: bool = False,
    band: Band = Band.MONTH,
) -> WidgetSpec:
    if default_size not in allowed_sizes:
        raise ValueError(f"{widget_id}: {default_size} is not one of {allowed_sizes}")
    return WidgetSpec(
        id=widget_id,
        title_key=f"dashboard_widgets.{widget_id}",
        icon=icon,
        default_size=default_size,
        allowed_sizes=allowed_sizes,
        legacy=legacy,
        band=band,
    )


_HALF = ((2, 2), (4, 2))
_CHART = ((2, 2), (4, 2), (4, 3))
_KPI = ((1, 1), (2, 1))

#: In the order the Customize dialog lists the widgets that are off.
_CATALOGUE: tuple[WidgetSpec, ...] = (
    _spec("balance_card", "account_balance", (2, 2), _HALF),
    _spec("budget_variance_month", "rule", (2, 2), _HALF),
    _spec("cashflow_chart", "bar_chart", (4, 2), _CHART),
    _spec("credit_utilization", "credit_card", (2, 2), _HALF),
    _spec("largest_transactions", "format_list_numbered", (2, 2), _HALF),
    _spec("month_card", "swap_vert", (2, 2), _HALF),
    _spec("month_expenses", "trending_down", (2, 1), _KPI, legacy=True),
    _spec("month_income", "trending_up", (2, 1), _KPI, legacy=True),
    _spec("month_net", "swap_vert", (2, 1), _KPI, legacy=True),
    _spec("net_worth", "account_balance_wallet", (2, 1), _KPI, legacy=True),
    _spec("net_worth_trend", "trending_up", (4, 2), _CHART),
    _spec("predicted_30d", "insights", (2, 1), _KPI, legacy=True),
    _spec("quick_actions", "bolt", (4, 1), ((4, 1), (4, 2)), band=Band.NOW),
    _spec("recent_transactions", "receipt_long", (4, 2), ((4, 2), (4, 3)), band=Band.LATEST),
    _spec("safe_to_spend", "savings", (2, 2), _HALF, band=Band.NOW),
    _spec("savings_rate_kpi", "savings", (2, 1), _KPI, legacy=True),
    _spec("savings_rate_trend", "show_chart", (4, 2), _CHART),
    _spec("top_merchants", "store", (2, 2), _HALF),
    _spec("total_balance", "account_balance", (2, 1), _KPI, legacy=True),
    _spec("upcoming_planned", "event_upcoming", (2, 2), _HALF),
    _spec("wizard_actions", "checklist", (4, 1), ((4, 1), (4, 2)), band=Band.NOW),
    _spec("ytd_summary", "calendar_today", (2, 2), _HALF),
)

WIDGETS: dict[str, WidgetSpec] = {spec.id: spec for spec in _CATALOGUE}

#: The dashboard a member starts with, in its order.
DEFAULT_WIDGETS: tuple[str, ...] = (
    "balance_card",
    "month_card",
    "wizard_actions",
    "cashflow_chart",
    "budget_variance_month",
    "top_merchants",
    "ytd_summary",
    "upcoming_planned",
    "largest_transactions",
    "savings_rate_trend",
    "quick_actions",
    "recent_transactions",
    "net_worth_trend",
)

#: Which merged card each single-figure KPI widget became. A member who kept only
#: the month tiles gets the month card, not both.
MERGED_KPI_FOR_LEGACY: dict[str, str] = {
    "total_balance": "balance_card",
    "month_income": "month_card",
    "month_expenses": "month_card",
    "month_net": "month_card",
    "predicted_30d": "month_card",
    "net_worth": "month_card",
    "savings_rate_kpi": "month_card",
}

#: What a phone leads with, whether or not the (desktop) layout has it.
HERO_WIDGET = "safe_to_spend"


def _row(widget_id: str, size: WidgetSize | None = None) -> LayoutRow:
    cols, rows = size or WIDGETS[widget_id].default_size
    return {"id": widget_id, "cols": cols, "rows": rows}


class DashboardLayout:
    """The rules of a layout, with no storage: what is kept, what is read, what a reset gives."""

    @staticmethod
    def selectable() -> list[str]:
        """The widgets the Customize dialog offers: all but the legacy ones."""
        return [spec.id for spec in _CATALOGUE if not spec.legacy]

    @staticmethod
    def default() -> list[LayoutRow]:
        """Every default widget, at its default size, in order."""
        return [_row(widget_id) for widget_id in DEFAULT_WIDGETS]

    @staticmethod
    def clean(entries: Iterable[Any]) -> list[LayoutRow]:
        """Known ids only, each once, each at a size it may take.

        A size the widget may not take, or none, becomes its default size: the
        size is the layout's business and the widget is the member's, so a bad
        size never makes a widget disappear.
        """
        cleaned: list[LayoutRow] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            widget_id = entry.get("id")
            if not isinstance(widget_id, str) or widget_id not in WIDGETS or widget_id in seen:
                continue
            cols, rows = entry.get("cols"), entry.get("rows")
            size = (cols, rows) if isinstance(cols, int) and isinstance(rows, int) else None
            if size not in WIDGETS[widget_id].allowed_sizes:
                size = None
            cleaned.append(_row(widget_id, size))
            seen.add(widget_id)
        return cleaned

    @staticmethod
    def migrate_legacy_kpis(entries: list[LayoutRow]) -> list[LayoutRow]:
        """Fold the seven single-figure KPI widgets into the two merged cards.

        Each card takes the place of the first widget it replaces, so a layout
        the member ordered keeps its shape; a card already there is not added
        again. A layout without a legacy id comes back unchanged.
        """
        legacy = [entry for entry in entries if entry["id"] in MERGED_KPI_FOR_LEGACY]
        if not legacy:
            return entries
        present = {entry["id"] for entry in entries}
        migrated: list[LayoutRow] = []
        for entry in entries:
            merged = MERGED_KPI_FOR_LEGACY.get(entry["id"])
            if merged is None:
                migrated.append(entry)
            elif merged not in present:
                present.add(merged)
                migrated.append(_row(merged))
        logger.info("A dashboard layout listed %d legacy KPI widget(s)", len(legacy))
        return migrated

    @classmethod
    def resolve(cls, stored: Any) -> list[LayoutRow]:
        """What the grid shows for a stored layout: cleaned, migrated, else the defaults."""
        if isinstance(stored, list):
            cleaned = cls.clean(stored)
            if cleaned:
                return cls.migrate_legacy_kpis(cleaned)
        return cls.default()

    @staticmethod
    def from_widget_ids(widget_ids: Any) -> list[LayoutRow]:
        """The id-only list of an older release, at default sizes."""
        if not isinstance(widget_ids, list):
            return []
        return DashboardLayout.clean({"id": widget_id} for widget_id in widget_ids)

    @staticmethod
    def reset_keep_enabled(widget_ids: Iterable[str]) -> list[LayoutRow]:
        """The given widgets in the default order at default sizes, the others after them.

        Nothing is switched on or off: widgets outside the defaults (switched on
        by the member) follow in their own order.
        """
        enabled: list[str] = []
        for widget_id in widget_ids:
            spec = WIDGETS.get(widget_id)
            if spec is not None and not spec.legacy and widget_id not in enabled:
                enabled.append(widget_id)
        canonical = [widget_id for widget_id in DEFAULT_WIDGETS if widget_id in enabled]
        extras = [widget_id for widget_id in enabled if widget_id not in DEFAULT_WIDGETS]
        return [_row(widget_id) for widget_id in canonical + extras]

    @staticmethod
    def phone_bands(layout: Sequence[LayoutRow]) -> list[tuple[Band, list[str]]]:
        """The widgets of each phone band, in the layout's order, the hero first.

        Band order is fixed. Legacy widgets have no band. The Watch band is
        always there (its figures are not widgets); another band only when it
        has a widget.
        """
        ids = [entry["id"] for entry in layout]
        if HERO_WIDGET not in ids:
            ids.insert(0, HERO_WIDGET)
        grouped: dict[Band, list[str]] = {band: [] for band, _key in BAND_ORDER}
        for widget_id in ids:
            spec = WIDGETS.get(widget_id)
            if spec is not None and not spec.legacy:
                grouped[spec.band].append(widget_id)
        return [
            (band, grouped[band])
            for band, _key in BAND_ORDER
            if grouped[band] or band is Band.WATCH
        ]


class DashboardLayoutService:
    """One member's layout, as ``member_preferences`` keeps it."""

    def __init__(self, session: AsyncSession, user_id: int) -> None:
        self.session = session
        self.user_id = user_id
        self._preferences = MemberPreferenceService(session)

    async def read(self) -> list[LayoutRow]:
        """The member's layout, ready to draw."""
        stored = await self._preferences.get(self.user_id, LAYOUT_KEY)
        return DashboardLayout.resolve(stored)

    async def save(self, entries: Sequence[LayoutRow]) -> list[LayoutRow]:
        """Keep a new order, new sizes or a new set of widgets.

        Unknown ids are left out (a page of an older or newer build may send
        one) and sizes put right; a layout left with no widget is refused, since
        the grid would have nothing to show and no way back but Customize.
        """
        cleaned = DashboardLayout.clean(entries)
        if not cleaned:
            raise ValidationError(
                "Keep at least one widget on the dashboard.",
                message_key="dashboard_widgets.min_one",
                field="entries",
            )
        await self._preferences.put(self.user_id, LAYOUT_KEY, cleaned)
        return DashboardLayout.resolve(cleaned)

    async def reset_layout(self, enabled: Sequence[str] | None) -> list[LayoutRow]:
        """Default order and sizes for the widgets that are on.

        ``enabled`` is what the Customize dialog has ticked, saved or not; without
        it, the widgets of the stored layout.
        """
        widget_ids = (
            list(enabled) if enabled is not None else [entry["id"] for entry in await self.read()]
        )
        layout = DashboardLayout.reset_keep_enabled(widget_ids)
        if not layout:
            raise ValidationError(
                "Keep at least one widget on the dashboard.",
                message_key="dashboard_widgets.min_one",
                field="enabled",
            )
        await self._preferences.put(self.user_id, LAYOUT_KEY, layout)
        return layout

    async def reset_widgets(self) -> list[LayoutRow]:
        """Every default widget on again, at its default size and place."""
        layout = DashboardLayout.default()
        await self._preferences.put(self.user_id, LAYOUT_KEY, layout)
        return layout
