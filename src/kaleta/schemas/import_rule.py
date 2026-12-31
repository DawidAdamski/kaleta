# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from pydantic_core import PydanticCustomError

__all__ = [
    "ImportRuleCreate",
    "ImportRuleResponse",
    "ImportRuleUpdate",
]


def _not_null[T](value: T | None) -> T:
    """A field may be left out of an update, but not set to null: its column needs a value."""
    if value is None:
        raise PydanticCustomError(
            "blank", "This field must not be null", {"message_key": "errors.field.blank"}
        )
    return value


class ImportRuleCreate(BaseModel):
    filename_pattern: str = Field(..., min_length=1, max_length=200)
    account_id: int
    column_mapping: dict[str, Any] = Field(default_factory=dict)
    encoding: str | None = Field(default=None, max_length=40)
    delimiter: str | None = Field(default=None, max_length=8)
    is_active: bool = True


class ImportRuleUpdate(BaseModel):
    # No min_length: a blank pattern is the service's refusal, with its own message key.
    filename_pattern: Annotated[str | None, AfterValidator(_not_null)] = Field(
        default=None, max_length=200
    )
    account_id: Annotated[int | None, AfterValidator(_not_null)] = None
    column_mapping: Annotated[dict[str, Any] | None, AfterValidator(_not_null)] = None
    encoding: str | None = None
    delimiter: str | None = None
    is_active: Annotated[bool | None, AfterValidator(_not_null)] = None


class ImportRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename_pattern: str
    account_id: int
    account_name: str | None = None
    column_mapping: dict[str, Any]
    encoding: str | None = None
    delimiter: str | None = None
    is_active: bool
    last_used_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
