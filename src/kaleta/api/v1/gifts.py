# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/gifts`` — the yearly gift grid: people by occasions, one amount per cell.

Every write of a cell answers with the whole year's grid, so that a page shows the
totals the server added up. People and occasions share their routes: ``people`` or
``occasions`` in the path names the side of the grid.
"""

from __future__ import annotations

import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_member_language, get_session
from kaleta.schemas.gift import (
    GIFT_SEARCH_MAX,
    GIFT_YEAR_MAX,
    GIFT_YEAR_MIN,
    GiftAmountSet,
    GiftArchive,
    GiftBuyableList,
    GiftCopied,
    GiftGrid,
    GiftLaneResponse,
    GiftLink,
    GiftMove,
    GiftName,
    GiftNoteSet,
    GiftRemoval,
    GiftStarted,
)
from kaleta.services.gift_service import GiftService, LaneKind

router = APIRouter(prefix="/gifts", tags=["Gifts"])

Lanes = Literal["people", "occasions"]
_KIND: dict[Lanes, LaneKind] = {"people": "person", "occasions": "occasion"}

_ID = 2_147_483_647
_LANE_404: dict[int | str, dict[str, Any]] = {404: {"description": "Person or occasion not found"}}
_CELL_404: dict[int | str, dict[str, Any]] = {404: {"description": "Gift not found"}}
YearPath = Annotated[int, Path(ge=GIFT_YEAR_MIN, le=GIFT_YEAR_MAX)]
IdPath = Annotated[int, Path(ge=1, le=_ID)]


@router.get(
    "/grid",
    response_model=GiftGrid,
    summary="Read one year's gift grid",
    description=(
        "People (rows) and occasions (columns), removed ones only where the year has "
        "their cells; the cells with their bought marks; every total; and which year a "
        "copy would come from. `year` defaults to the current one. Writes nothing."
    ),
)
async def read_grid(
    year: int | None = Query(None, ge=GIFT_YEAR_MIN, le=GIFT_YEAR_MAX),
    session: AsyncSession = Depends(get_session),
) -> GiftGrid:
    wanted = year if year is not None else datetime.date.today().year
    return await GiftService(session).grid(wanted)


@router.post(
    "/occasions/defaults",
    response_model=GiftStarted,
    summary="Start the grid with the default occasions",
    description=(
        "Birthday, name day, Christmas, Easter, St Nicholas' Day and Other, in the "
        "language of this browser session (English for a bearer token), for a family "
        "that never had an occasion. Does nothing otherwise, also when every occasion "
        "was removed since."
    ),
)
async def start_grid(
    session: AsyncSession = Depends(get_session),
    language: str = Depends(get_member_language),
) -> GiftStarted:
    return GiftStarted(created=await GiftService(session).start(language))


@router.put(
    "/years/{year}/cells/{person_id}/{occasion_id}",
    response_model=GiftGrid,
    summary="Plan one gift",
    description=(
        "The amount planned for this person and occasion in `year`, rounded to the "
        "grosz. A cell that is there keeps its note and its bought mark. Answers with "
        "the year's grid."
    ),
    responses=_LANE_404,
)
async def set_amount(
    data: GiftAmountSet,
    year: YearPath,
    person_id: IdPath,
    occasion_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> GiftGrid:
    service = GiftService(session)
    await service.set_amount(year, person_id, occasion_id, data.amount)
    return await service.grid(year)


@router.delete(
    "/years/{year}/cells/{person_id}/{occasion_id}",
    response_model=GiftGrid,
    summary="Empty one gift",
    description=(
        "Deletes the cell with its note; the expenses that paid for it stay in the "
        "ledger, unlinked. An empty cell stays empty. Answers with the year's grid."
    ),
    responses=_LANE_404,
)
async def clear_cell(
    year: YearPath,
    person_id: IdPath,
    occasion_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> GiftGrid:
    service = GiftService(session)
    await service.clear_cell(year, person_id, occasion_id)
    return await service.grid(year)


@router.put(
    "/cells/{cell_id}/note",
    response_model=GiftGrid,
    summary="Write a gift's note",
    description="A blank note removes it. Answers with the grid of the gift's year.",
    responses=_CELL_404,
)
async def set_note(
    data: GiftNoteSet,
    cell_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> GiftGrid:
    service = GiftService(session)
    cell = await service.set_note(cell_id, data.note)
    return await service.grid(cell.year)


@router.put(
    "/cells/{cell_id}/bought",
    response_model=GiftGrid,
    summary="Mark a gift as bought",
    description=(
        "Links the expense that paid for it; the linked expenses add up to its actual "
        "cost. An expense pays for one gift at most. Answers with the grid of the "
        "gift's year."
    ),
    responses={
        404: {"description": "Gift or transaction not found"},
        409: {"description": "The transaction already pays for another gift"},
        422: {"description": "The transaction is no expense"},
    },
)
async def mark_bought(
    data: GiftLink,
    cell_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> GiftGrid:
    service = GiftService(session)
    await service.link_transaction(cell_id, data.transaction_id)
    return await service.grid(await service.year_of(cell_id))


@router.delete(
    "/cells/{cell_id}/bought",
    response_model=GiftGrid,
    summary="Mark a gift as not bought",
    description=(
        "Unlinks every expense from it; it is planned again. Answers with the grid of "
        "the gift's year."
    ),
    responses=_CELL_404,
)
async def mark_not_bought(
    cell_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> GiftGrid:
    service = GiftService(session)
    await service.mark_not_bought(cell_id)
    return await service.grid(await service.year_of(cell_id))


@router.get(
    "/buyable",
    response_model=GiftBuyableList,
    summary="Expenses that can pay for a gift",
    description=(
        "Expenses not linked to any gift, newest first, at most `limit`. `search` finds "
        "older ones too, by description, amount (`189.99`) or date (`2026-06`); `more` "
        "says that matches were left out."
    ),
)
async def list_buyable(
    search: str | None = Query(None, max_length=GIFT_SEARCH_MAX),
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
) -> GiftBuyableList:
    return await GiftService(session).search_buyable(search, limit)


@router.post(
    "/years/{year}/copy-previous",
    response_model=GiftCopied,
    summary="Start a year as a copy of the year before",
    description=(
        "Copies the amounts and notes of the live people and occasions; nothing is "
        "bought in the copy. Refused when the year has gifts already, or the year "
        "before has none."
    ),
    responses={409: {"description": "The year has gifts already"}},
)
async def copy_previous(
    year: Annotated[int, Path(ge=GIFT_YEAR_MIN + 1, le=GIFT_YEAR_MAX)],
    session: AsyncSession = Depends(get_session),
) -> GiftCopied:
    return await GiftService(session).copy_previous(year)


@router.post(
    "/{lanes}",
    response_model=GiftLaneResponse,
    status_code=201,
    summary="Add a person or an occasion",
    description="A new row (`people`) or column (`occasions`) at the end. Names are unique.",
    responses={409: {"description": "The name is in the grid already"}},
)
async def add_lane(
    data: GiftName,
    lanes: Lanes,
    session: AsyncSession = Depends(get_session),
) -> GiftLaneResponse:
    return await GiftService(session).add_lane(_KIND[lanes], data)


@router.put(
    "/{lanes}/{lane_id}",
    response_model=GiftLaneResponse,
    summary="Rename a person or an occasion",
    responses={**_LANE_404, 409: {"description": "The name is in the grid already"}},
)
async def rename_lane(
    data: GiftName,
    lanes: Lanes,
    lane_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> GiftLaneResponse:
    return await GiftService(session).rename_lane(_KIND[lanes], lane_id, data)


@router.post(
    "/{lanes}/{lane_id}/move",
    status_code=204,
    summary="Move a person or an occasion",
    description="Swaps it with its live neighbour: `-1` up or left, `1` down or right.",
    responses=_LANE_404,
)
async def move_lane(
    data: GiftMove,
    lanes: Lanes,
    lane_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> Response:
    await GiftService(session).move_lane(_KIND[lanes], lane_id, data.step)
    return Response(status_code=204)


@router.get(
    "/{lanes}/{lane_id}/removal",
    response_model=GiftRemoval,
    summary="What removing a person or an occasion takes off",
    description=(
        "The not-bought amounts of `from_year` and later, which the removal deletes. "
        "`from_year` defaults to the current year. Writes nothing."
    ),
    responses=_LANE_404,
)
async def read_removal(
    lanes: Lanes,
    lane_id: IdPath,
    from_year: int | None = Query(None, ge=GIFT_YEAR_MIN, le=GIFT_YEAR_MAX),
    session: AsyncSession = Depends(get_session),
) -> GiftRemoval:
    return await GiftService(session).removal(_KIND[lanes], lane_id, from_year)


@router.post(
    "/{lanes}/{lane_id}/archive",
    status_code=204,
    summary="Remove a person or an occasion from the grid",
    description=(
        "Deletes its not-bought amounts from `from_year` on; bought gifts and earlier "
        "years stay, under its name, as history."
    ),
    responses=_LANE_404,
)
async def archive_lane(
    data: GiftArchive,
    lanes: Lanes,
    lane_id: IdPath,
    session: AsyncSession = Depends(get_session),
) -> Response:
    await GiftService(session).archive_lane(_KIND[lanes], lane_id, data.from_year)
    return Response(status_code=204)
