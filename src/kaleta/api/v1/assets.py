# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/api/v1/assets`` — physical assets: a flat, a car, what they are worth."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.exceptions import NotFoundError
from kaleta.models.asset import Asset
from kaleta.schemas.asset import AssetCreate, AssetResponse, AssetUpdate
from kaleta.services.asset_service import AssetService

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Asset not found"}}
_422: dict[int | str, dict[str, Any]] = {
    422: {"description": "A blank or too long name, or a value below zero"}
}

#: An asset's id, within the column's range.
AssetId = Annotated[int, Path(ge=1, le=2**31 - 1)]

router = APIRouter(prefix="/assets", tags=["Assets"])


def _not_found(asset_id: int) -> NotFoundError:
    return NotFoundError(f"Asset {asset_id} not found", message_key="errors.asset.not_found")


def _found(asset: Asset | None, asset_id: int) -> AssetResponse:
    if asset is None:
        raise _not_found(asset_id)
    return AssetResponse.model_validate(asset)


@router.get("/", response_model=list[AssetResponse], summary="List physical assets")
async def list_assets(session: AsyncSession = Depends(get_session)) -> list[AssetResponse]:
    return [AssetResponse.model_validate(a) for a in await AssetService(session).list()]


@router.post(
    "/",
    response_model=AssetResponse,
    status_code=201,
    summary="Add a physical asset",
    description="The name is stripped and must not be blank; the value is not below zero.",
    responses=_422,
)
async def create_asset(
    data: AssetCreate, session: AsyncSession = Depends(get_session)
) -> AssetResponse:
    return AssetResponse.model_validate(await AssetService(session).create(data))


@router.patch(
    "/{asset_id}",
    response_model=AssetResponse,
    summary="Change a physical asset",
    description=(
        "Changes the fields sent. `null` clears the purchase date or price, and leaves "
        "name, type, value and description as they are."
    ),
    responses={**_404, **_422},
)
async def update_asset(
    asset_id: AssetId, data: AssetUpdate, session: AsyncSession = Depends(get_session)
) -> AssetResponse:
    return _found(await AssetService(session).update(asset_id, data), asset_id)


@router.delete("/{asset_id}", status_code=204, summary="Delete a physical asset", responses=_404)
async def delete_asset(asset_id: AssetId, session: AsyncSession = Depends(get_session)) -> None:
    if not await AssetService(session).delete(asset_id):
        raise _not_found(asset_id)
