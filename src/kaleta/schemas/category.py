# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from kaleta.models.category import CategoryType

__all__ = [
    "CATEGORY_NAME_MAX",
    "CategoryCreate",
    "CategoryOption",
    "CategoryResponse",
    "CategoryType",
    "CategoryUpdate",
]


#: As long as a category's name may be. A template adds the copy's name to its own.
CATEGORY_NAME_MAX = 100


def _named(value: str) -> str:
    if not value:
        raise PydanticCustomError(
            "blank", "A category needs a name", {"message_key": "categories.name_required"}
        )
    return value


_Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=CATEGORY_NAME_MAX),
    AfterValidator(_named),
]
_CategoryId = Annotated[int, Field(ge=1, le=2**31 - 1)]


class CategoryCreate(BaseModel):
    name: _Name
    type: CategoryType
    parent_id: _CategoryId | None = None


class CategoryUpdate(BaseModel):
    name: _Name | None = None
    type: CategoryType | None = None
    parent_id: _CategoryId | None = None


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    type: CategoryType
    parent_id: int | None = None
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
