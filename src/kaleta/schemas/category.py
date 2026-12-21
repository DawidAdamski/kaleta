# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from kaleta.models.category import CategoryType

__all__ = [
    "CategoryBase",
    "CategoryCreate",
    "CategoryOption",
    "CategoryResponse",
    "CategoryType",
    "CategoryUpdate",
]


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    type: CategoryType
    parent_id: int | None = None


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    type: CategoryType | None = None
    parent_id: int | None = None


class CategoryResponse(CategoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
    #: The one flagged root of the subscriptions tree — the subscriptions
    #: tracker and the unplanned radar read it, so the view protects it from
    #: deletion.
    is_subscriptions_root: bool = False
    children: list[CategoryResponse] = []


class CategoryOption(BaseModel):
    """One line of a category picker."""

    id: int
    label: str = Field(description='"Parent → Child", or the name of a root category')
    type: CategoryType


CategoryResponse.model_rebuild()
