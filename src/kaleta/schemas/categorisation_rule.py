# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    ValidatorFunctionWrapHandler,
    WrapValidator,
)
from pydantic_core import PydanticCustomError

from kaleta.models.categorisation_rule import RuleMatchMode

__all__ = [
    "CategorisationRuleCreate",
    "CategorisationRuleResponse",
    "CategorisationRuleSuggestion",
    "CategorisationRuleSuggestionRequest",
    "CategorisationRuleUpdate",
    "RuleMatchMode",
]


#: Nine digits: enough for anybody, and it fits the column.
_MAX_PRIORITY = 999_999_999


def _not_empty(value: str) -> str:
    if not value:
        raise PydanticCustomError(
            "string_too_short", "A rule needs a pattern", {"message_key": "rules.pattern_required"}
        )
    return value


def _known_id(value: object, check: ValidatorFunctionWrapHandler) -> int:
    try:
        category_id: int = check(value)
    except ValidationError:
        raise PydanticCustomError(
            "category_id", "A rule needs a category", {"message_key": "rules.category_required"}
        ) from None
    return category_id


def _whole_number(value: object, check: ValidatorFunctionWrapHandler) -> int:
    try:
        priority: int = check(value)
    except ValidationError:
        raise PydanticCustomError(
            "priority",
            "A priority is a whole number with at most nine digits",
            {"message_key": "errors.rule.priority"},
        ) from None
    return priority


#: Not ``StrippedText``: a length on that is reported as the length of a list.
_Pattern = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=200),
    AfterValidator(_not_empty),
]

#: An id the database can hold; a form in which nothing is picked yet sends 0.
_CategoryId = Annotated[int, Field(ge=1, le=2**31 - 1), WrapValidator(_known_id)]
_Priority = Annotated[int, Field(ge=-_MAX_PRIORITY, le=_MAX_PRIORITY), WrapValidator(_whole_number)]


class CategorisationRuleCreate(BaseModel):
    pattern: _Pattern
    category_id: _CategoryId
    match_mode: RuleMatchMode = RuleMatchMode.CONTAINS
    is_active: bool = True
    priority: _Priority = 0


class CategorisationRuleUpdate(BaseModel):
    pattern: _Pattern | None = None
    category_id: _CategoryId | None = None
    match_mode: RuleMatchMode | None = None
    is_active: bool | None = None
    priority: _Priority | None = None


class CategorisationRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pattern: str
    match_mode: RuleMatchMode
    category_id: int
    category_name: str | None = None
    is_active: bool
    priority: int


class CategorisationRuleSuggestion(BaseModel):
    """Offer to create a rule after repeated manual categorisations."""

    pattern: str
    category_id: int
    category_name: str
    match_count: int


class CategorisationRuleSuggestionRequest(BaseModel):
    """A categorisation just made by hand: would a rule for it be worth offering?"""

    payee_name: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=500)
    category_id: int
