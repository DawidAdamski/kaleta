# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings → Data: clear the family's data, and fill it with example data."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_browser_user_id, get_session
from kaleta.schemas.data import (
    ClearDataRequest,
    SeedRequest,
    SeedResetResponse,
    SeedResponse,
    SeedStatusResponse,
)
from kaleta.services.data_service import DataService

router = APIRouter(prefix="/data", tags=["Data"])

_BROWSER_ONLY = "For a browser session only: a bearer token is refused with 401."


@router.post(
    "/clear",
    status_code=204,
    summary="Delete all of the family's data",
    description=(
        "Accounts, transactions, budgets, plans and everything else the example data "
        "can occupy; members, logins and tokens stay. `confirm` must be the word "
        f"`DELETE`, or nothing happens (422). {_BROWSER_ONLY}"
    ),
    responses={401: {"description": "No browser session, or a bearer token"}},
)
async def clear_data(
    data: ClearDataRequest,
    _browser_user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await DataService(session).clear_all()


@router.get(
    "/seed",
    response_model=SeedStatusResponse,
    summary="Which features hold example data",
    description="Every feature with example data, in the order its seeder runs, and its rows.",
)
async def seed_status(session: AsyncSession = Depends(get_session)) -> SeedStatusResponse:
    return await DataService(session).seed_features_status()


@router.post(
    "/seed",
    response_model=SeedResponse,
    summary="Add example data to some features",
    description=(
        "Fills in the named features and what they stand on, and leaves alone any that "
        "already have example data (`skipped`). Nothing is deleted. A key that names no "
        f"feature is refused (422) before anything is written. {_BROWSER_ONLY}"
    ),
    responses={401: {"description": "No browser session, or a bearer token"}},
)
async def seed(
    data: SeedRequest,
    _browser_user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> SeedResponse:
    return await DataService(session).seed_and_report(data.keys)


@router.post(
    "/seed/reset",
    response_model=SeedResetResponse,
    summary="Replace all data with a fresh example dataset",
    description=(
        "Deletes what `POST /data/clear` deletes, then seeds every feature and empties "
        f"the change history. {_BROWSER_ONLY}"
    ),
    responses={401: {"description": "No browser session, or a bearer token"}},
)
async def reset_to_example_data(
    _browser_user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> SeedResetResponse:
    tables = await DataService(session).seed()
    return SeedResetResponse(tables=tables, transactions=tables.get("transactions", 0))
