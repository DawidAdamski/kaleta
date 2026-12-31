# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exchange rates: the family's own, and the instance's NBP rates beside them."""

from __future__ import annotations

import contextlib
import math
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.auth.login_rate_limit import RATE_LIMITER_BACKEND_ERRORS, nbp_fetch_throttle
from kaleta.exceptions import ConflictError, NotFoundError
from kaleta.schemas.currency_rate import (
    CurrencyRateCreate,
    CurrencyRateEntry,
    CurrencyRateResponse,
    CurrencyRatesOverview,
)
from kaleta.schemas.nbp import NbpFetchResult
from kaleta.services.currency_rate_service import CurrencyRateService
from kaleta.services.nbp_rate_service import NbpRateService

router = APIRouter(prefix="/currency-rates", tags=["Currency rates"])

#: One fetch serves the whole instance, so one key throttles it for everyone.
_NBP_THROTTLE_KEY = "table_a"

CurrencyQuery = Annotated[
    str,
    Query(
        pattern=r"^[A-Z]{3}$",
        description="The member's default currency, which the listed pairs end in",
    ),
]

_404: dict[int | str, dict[str, Any]] = {
    404: {"description": "The family has no rate with this id (NBP rows are never deletable)"}
}


@router.get(
    "",
    response_model=CurrencyRatesOverview,
    summary="Recent exchange rates for the member's currencies",
    description=(
        "Up to five recent rates per pair, newest first: the stored pairs that end in "
        "`currency`, and one for each other currency of the family's accounts. The "
        "family's own rates are `deletable`; NBP rows are the instance's and are not. "
        "Also what the add form offers and preselects."
    ),
)
async def list_rates(
    currency: CurrencyQuery = "PLN",
    session: AsyncSession = Depends(get_session),
) -> CurrencyRatesOverview:
    return await CurrencyRateService(session).overview(currency)


@router.post(
    "",
    response_model=list[CurrencyRateResponse],
    status_code=201,
    summary="Record an exchange rate",
    description=(
        "1 `from_currency` is `rate` `to_currency` on `date`. With `also_inverse` (the "
        "default) `1 / rate` is stored the other way round as well, in the same commit. "
        "Answers the rows stored. The date is required."
    ),
    responses={422: {"description": "One currency twice, or a rate that cannot be stored"}},
)
async def create_rate(
    data: CurrencyRateEntry,
    session: AsyncSession = Depends(get_session),
) -> list[CurrencyRateResponse]:
    rows = await CurrencyRateService(session).create_with_inverse(
        CurrencyRateCreate(
            date=data.date,
            from_currency=data.from_currency,
            to_currency=data.to_currency,
            rate=data.rate,
        ),
        also_inverse=data.also_inverse,
    )
    return [CurrencyRateResponse.model_validate(row) for row in rows]


@router.delete(
    "/{rate_id}",
    status_code=204,
    summary="Delete one of the family's own rates",
    description="An NBP row's id is not one of the family's rates, so it answers 404.",
    responses=_404,
)
async def delete_rate(rate_id: int, session: AsyncSession = Depends(get_session)) -> None:
    if not await CurrencyRateService(session).delete(rate_id):
        raise NotFoundError("Exchange rate not found", message_key="errors.data.rate_not_found")


@router.post(
    "/nbp",
    response_model=NbpFetchResult,
    summary="Fetch the latest NBP Table A for the instance",
    description=(
        "Stores one mid per currency in the instance's NBP rates, which every family "
        "reads. At most once every 15 minutes per instance, counted from the last "
        "fetch that succeeded or is under way: earlier it answers 409 `nbp_throttled` "
        "with the minutes and seconds left. NBP unreachable answers 503, and the next "
        "fetch may follow at once."
    ),
    responses={
        409: {"description": "Fetched less than 15 minutes ago"},
        503: {"description": "NBP could not be reached or answered something unusable"},
    },
)
async def fetch_nbp_rates(
    # The family's session: ``NbpRate`` names the registry's schema itself, so the
    # rows land in the instance's table, which every family reads.
    session: AsyncSession = Depends(get_session),
) -> NbpFetchResult:
    if not _reserve_nbp_fetch():
        remaining = _nbp_wait_seconds()
        raise ConflictError(
            "NBP rates were fetched less than 15 minutes ago.",
            code="nbp_throttled",
            message_key="settings.nbp_throttled",
            params={"minutes": max(1, math.ceil(remaining / 60)), "seconds": remaining},
        )
    try:
        return await NbpRateService(session).import_latest()
    except BaseException:
        # A failed fetch may be tried again at once.
        with contextlib.suppress(*RATE_LIMITER_BACKEND_ERRORS):
            nbp_fetch_throttle.release(_NBP_THROTTLE_KEY)
        raise


def _reserve_nbp_fetch() -> bool:
    """Take the interval before the fetch, so a second request meanwhile is refused.

    A limiter that is down lets the fetch through (one extra NBP call).
    """
    try:
        return nbp_fetch_throttle.allow(_NBP_THROTTLE_KEY)
    except RATE_LIMITER_BACKEND_ERRORS:
        return True


def _nbp_wait_seconds() -> int:
    """Seconds until the next fetch; a limiter that is down lets it through (one extra call)."""
    try:
        return nbp_fetch_throttle.retry_after_seconds(_NBP_THROTTLE_KEY)
    except RATE_LIMITER_BACKEND_ERRORS:
        return 0
