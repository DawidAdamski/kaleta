# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/ledger`` — the ledger one page at a time, as the transactions screen shows it."""

from __future__ import annotations

import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.core.weeks import DEFAULT_WEEK_START_MODE, WeekStartMode
from kaleta.models.transaction import TransactionType
from kaleta.schemas.ledger import (
    LEDGER_MAX_IDS,
    LEDGER_PAGE_SIZE_MAX,
    LEDGER_PAGE_SIZE_MIN,
    LEDGER_SEARCH_MAX,
    LEDGER_UPCOMING_DAYS_MAX,
    LedgerMembersResponse,
    LedgerNetRequest,
    LedgerNetResponse,
    LedgerPageResponse,
    QueryRowId,
)
from kaleta.schemas.ledger_preferences import LedgerGrouping
from kaleta.services.ledger_service import LedgerFilters, LedgerService

router = APIRouter(prefix="/ledger", tags=["Ledger"])


def _ids(description: str) -> Any:
    """A filter of ids: each a real row id, at most ``LEDGER_MAX_IDS`` of them."""
    return Query(default=[], max_length=LEDGER_MAX_IDS, description=description)


@router.get(
    "",
    response_model=LedgerPageResponse,
    summary="One page of the ledger",
    description=(
        "The transactions that match every filter, newest first, one page at a time: "
        "each row signed (money in positive), with its account, category (`Parent → "
        "Child`) or split lines, payee, tags, who added it and whether it counts in a "
        "net. A page past the end serves the last one; `page` says which was served.\n\n"
        "`grouping` cuts the page into week or month bands, each with the nets of its "
        "recorded rows (transfers left out), one per currency: amounts of two currencies "
        "are never added up. Weeks follow `week_start`.\n\n"
        "The first page is headed by the planned payments due from today to "
        "`upcoming_days` ahead (within the date filter), unless a tag or `user_ids` "
        "filter is set: a plan has no tags and nobody has added it yet. They are not "
        "counted in `total` and never in a net.\n\n"
        "`search` looks in descriptions (and plan names), case-insensitive. It reads at "
        "most the newest 100,000 rows of the other filters; `search_truncated` says when "
        "older rows were left unread."
    ),
)
async def ledger_page(
    account_ids: list[QueryRowId] = _ids("Only these accounts"),
    category_ids: list[QueryRowId] = _ids("Only rows with one of these categories"),
    tag_ids: list[QueryRowId] = _ids("Only rows with one of these tags"),
    user_ids: list[QueryRowId] = _ids("Only rows these members added"),
    tx_types: list[TransactionType] = Query(
        default=[], alias="type", max_length=len(TransactionType), description="Only these types"
    ),
    date_from: datetime.date | None = Query(None, description="First day (inclusive)"),
    date_to: datetime.date | None = Query(None, description="Last day (inclusive)"),
    search: str | None = Query(None, max_length=LEDGER_SEARCH_MAX),
    page: int = Query(1, ge=1, le=2**31 - 1, description="Page number (1-based)"),
    page_size: int = Query(50, ge=LEDGER_PAGE_SIZE_MIN, le=LEDGER_PAGE_SIZE_MAX),
    grouping: LedgerGrouping = Query("none"),
    week_start: WeekStartMode = Query(DEFAULT_WEEK_START_MODE),
    upcoming_days: int = Query(
        0, ge=0, le=LEDGER_UPCOMING_DAYS_MAX, description="Days ahead for planned rows; 0 is off"
    ),
    session: AsyncSession = Depends(get_session),
) -> LedgerPageResponse:
    filters = LedgerFilters(
        date_from=date_from,
        date_to=date_to,
        account_ids=account_ids,
        category_ids=category_ids,
        tx_types=tx_types,
        tag_ids=tag_ids,
        user_ids=user_ids,
        search=search.strip() or None if search is not None else None,
    )
    served = await LedgerService(session).page(
        filters,
        page=page,
        page_size=page_size,
        grouping=grouping,
        week_mode=week_start,
        upcoming_days=upcoming_days,
    )
    return served.response


_404: dict[int | str, dict[str, Any]] = {404: {"description": "A transaction does not exist"}}


@router.post(
    "/net",
    response_model=LedgerNetResponse,
    summary="The net of a selection",
    description=(
        "What the listed transactions did to the money, signed as the ledger signs "
        "them, one net per currency (never added across currencies); transfers count "
        "as nothing. One id that is not a transaction refuses the whole sum. At most "
        "1,000 ids."
    ),
    responses=_404,
)
async def ledger_net(
    data: LedgerNetRequest, session: AsyncSession = Depends(get_session)
) -> LedgerNetResponse:
    count, nets = await LedgerService(session).net_of(data.ids)
    return LedgerNetResponse(count=count, nets=nets)


@router.get(
    "/members",
    response_model=LedgerMembersResponse,
    summary="Who can have added a row",
    description=(
        "The family's members by id with the name the ledger's \"Added by\" shows, and "
        "whether there is more than one of them (only then does the ledger show the column "
        "and its filter)."
    ),
)
async def ledger_members(session: AsyncSession = Depends(get_session)) -> LedgerMembersResponse:
    return await LedgerService(session).members()
