# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import get_session
from kaleta.exceptions import NotFoundError
from kaleta.models.category import Category, CategoryType
from kaleta.schemas.category import (
    CategoryCreate,
    CategoryOption,
    CategoryResponse,
    CategoryUpdate,
)
from kaleta.services.category_service import CategoryService

_404: dict[int | str, dict[str, Any]] = {404: {"description": "Category not found"}}
_409: dict[int | str, dict[str, Any]] = {
    409: {"description": "The name is taken there, or the type does not fit the tree"}
}

router = APIRouter(prefix="/categories", tags=["Categories"])


def _found(category: Category | None) -> Category:
    if category is None:
        raise NotFoundError("Category not found", message_key="errors.category.not_found")
    return category


@router.get(
    "/",
    response_model=list[CategoryResponse],
    summary="List categories",
    description=(
        "Returns all categories. Each category may contain nested `children` (subcategories). "
        "Use the `type` filter to return only `income` or `expense` categories."
    ),
)
async def list_categories(
    type: CategoryType | None = Query(None, description="Filter by category type"),
    session: AsyncSession = Depends(get_session),
) -> list[CategoryResponse]:
    return await CategoryService(session).list_flat(type=type)


@router.get(
    "/tree",
    response_model=list[CategoryResponse],
    summary="The category tree",
    description=(
        "The top-level categories with their subcategories in `children`, each category "
        "once and each level by name. Income and expense come in one list; see `type`."
    ),
)
async def category_tree(session: AsyncSession = Depends(get_session)) -> list[CategoryResponse]:
    return await CategoryService(session).list_tree()


@router.post(
    "/",
    response_model=CategoryResponse,
    status_code=201,
    summary="Create a category",
    description=(
        "Creates a new category. Set `parent_id` to nest it under an existing category. "
        "`type` must match the parent's type when `parent_id` is provided, and the parent "
        "must be a top-level category: the tree has two levels."
    ),
    responses={**_404, **_409},
)
async def create_category(
    data: CategoryCreate,
    session: AsyncSession = Depends(get_session),
) -> CategoryResponse:
    service = CategoryService(session)
    return await service.describe(await service.create(data))


@router.get(
    "/options",
    response_model=list[CategoryOption],
    summary="List categories for a picker",
    description=(
        "Every category as one line, in the order to show them: a root category by its name, "
        "followed by its children as `Parent → Child`."
    ),
)
async def list_category_options(
    type: CategoryType | None = Query(None, description="Filter by category type"),
    session: AsyncSession = Depends(get_session),
) -> list[CategoryOption]:
    return await CategoryService(session).list_options(type=type)


@router.get(
    "/{category_id}",
    response_model=CategoryResponse,
    summary="Get category by ID",
    responses=_404,
)
async def get_category(
    category_id: int,
    session: AsyncSession = Depends(get_session),
) -> CategoryResponse:
    service = CategoryService(session)
    return await service.describe(_found(await service.get(category_id)))


@router.put(
    "/{category_id}",
    response_model=CategoryResponse,
    summary="Update a category",
    description=(
        "Partially updates a category. Only fields included in the request body are changed. "
        "A category with subcategories cannot move under another one, and its type changes "
        "only when they have the new type already."
    ),
    responses={**_404, **_409},
)
async def update_category(
    category_id: int,
    data: CategoryUpdate,
    session: AsyncSession = Depends(get_session),
) -> CategoryResponse:
    service = CategoryService(session)
    return await service.describe(_found(await service.update(category_id, data)))


@router.delete(
    "/{category_id}",
    status_code=204,
    summary="Delete a category",
    description=(
        "Deletes a category with its subcategories, their budgets and their categorisation "
        "rules. The transactions stay, without a category. The root of the subscriptions "
        "(`is_subscriptions_root`) cannot be deleted."
    ),
    responses={**_404, 409: {"description": "The category is the root of the subscriptions"}},
)
async def delete_category(
    category_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    service = CategoryService(session)
    _found(await service.get(category_id))
    await service.delete(category_id)
