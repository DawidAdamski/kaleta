# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dashboard: a member's layout of it, and the figures of the phone's Watch band.

Each widget asks for its own data (``dashboard_money``, ``dashboard_activity``), so a
slow one never holds up the others; the page needs only the layout to draw.
"""

from __future__ import annotations

import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_current_user_id, get_session
from kaleta.schemas.dashboard import (
    DashboardBand,
    DashboardLayoutEntry,
    DashboardLayoutReset,
    DashboardLayoutResponse,
    DashboardLayoutUpdate,
    DashboardWatchResponse,
    DashboardWidgetId,
    DashboardWidgetInfo,
    WidgetSizeResponse,
)
from kaleta.services.dashboard_layout_service import (
    BAND_ORDER,
    WIDGETS,
    DashboardLayout,
    DashboardLayoutService,
    LayoutRow,
)
from kaleta.services.dashboard_watch_service import DashboardWatchService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

#: Three capital letters, such as ``PLN``.
CurrencyQuery = Annotated[str, Query(pattern=r"^[A-Z]{3}$")]

_BAND_TITLES = dict(BAND_ORDER)


def _answer(layout: list[LayoutRow]) -> DashboardLayoutResponse:
    catalogue = []
    for widget_id in DashboardLayout.selectable():
        spec = WIDGETS[widget_id]
        default_cols, default_rows = spec.default_size
        catalogue.append(
            DashboardWidgetInfo(
                id=DashboardWidgetId(spec.id),
                title_key=spec.title_key,
                icon=spec.icon,
                default_size=WidgetSizeResponse(cols=default_cols, rows=default_rows),
                allowed_sizes=[
                    WidgetSizeResponse(cols=cols, rows=rows) for cols, rows in spec.allowed_sizes
                ],
            )
        )
    return DashboardLayoutResponse(
        entries=[DashboardLayoutEntry.model_validate(entry) for entry in layout],
        bands=[
            DashboardBand(
                band=band.value,
                title_key=_BAND_TITLES[band],
                widgets=[DashboardWidgetId(widget_id) for widget_id in widgets],
            )
            for band, widgets in DashboardLayout.phone_bands(layout)
        ],
        catalogue=catalogue,
        today=datetime.date.today(),
    )


@router.get(
    "/layout",
    response_model=DashboardLayoutResponse,
    summary="Read the member's dashboard",
    description=(
        "The widgets of the desktop grid in their order and sizes, the phone's bands, and "
        "the widgets on offer. A member who never changed it gets the default dashboard; "
        "a layout that still names the seven single-figure KPI widgets reads as the two "
        "cards that replaced them."
    ),
)
async def read_layout(
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> DashboardLayoutResponse:
    return _answer(await DashboardLayoutService(session, user_id).read())


@router.put(
    "/layout",
    response_model=DashboardLayoutResponse,
    summary="Save the member's dashboard",
    description=(
        "The whole layout in its new order. Each widget once; a size the widget may not "
        "take, or none, is its default size. A layout without a widget is refused."
    ),
)
async def save_layout(
    data: DashboardLayoutUpdate,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> DashboardLayoutResponse:
    entries = [entry.model_dump(mode="json") for entry in data.entries]
    return _answer(await DashboardLayoutService(session, user_id).save(entries))


@router.post(
    "/layout/reset",
    response_model=DashboardLayoutResponse,
    summary="Reset the member's dashboard",
    description=(
        "`layout`: the same widgets in the default order at their default sizes, the "
        "member's extra widgets after them; `enabled` names the widgets to keep when the "
        "Customize dialog has changed them unsaved. `widgets`: the default dashboard."
    ),
)
async def reset_layout(
    data: DashboardLayoutReset,
    user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> DashboardLayoutResponse:
    service = DashboardLayoutService(session, user_id)
    if data.kind == "widgets":
        return _answer(await service.reset_widgets())
    enabled = None if data.enabled is None else [widget.value for widget in data.enabled]
    return _answer(await service.reset_layout(enabled))


@router.get(
    "/watch",
    response_model=DashboardWatchResponse,
    summary="Read the Watch band's figures",
    description=(
        "Net worth, the savings rate over the last six whole months, all accounts' balance "
        "30 days from now and how many months the emergency funds cover. The forecast is "
        "the slow one: it is computed off the event loop, and kept for the family."
    ),
)
async def read_watch(
    currency: CurrencyQuery = "PLN",
    session: AsyncSession = Depends(get_session),
) -> DashboardWatchResponse:
    figures = await DashboardWatchService(session).figures(currency)
    return DashboardWatchResponse(
        net_worth=figures.net_worth,
        savings_rate_pct=figures.savings_rate_pct,
        predicted_balance_30d=figures.predicted_balance_30d,
        emergency_cover_months=figures.emergency_cover_months,
    )
