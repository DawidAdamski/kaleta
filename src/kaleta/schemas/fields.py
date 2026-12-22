# SPDX-License-Identifier: AGPL-3.0-or-later
"""Field types that several forms share: what a member may type, and what is kept of it.

For requests only. A response reads what is stored, which may be older than a rule here.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator
from pydantic_core import PydanticCustomError

#: ``#rgb`` or ``#rrggbb``; a colour picker may add two more digits for the opacity.
_HEX_COLOR = re.compile(r"(#[0-9A-Fa-f]{6})(?:[0-9A-Fa-f]{2})?|(#[0-9A-Fa-f]{3})")
#: The page hands the name to a component that reads ``img:`` and the like as an address.
_ICON_NAME = re.compile(r"[A-Za-z0-9_-]+")

#: The largest amount a money column (``Numeric(15, 2)``) holds, above zero or below.
MAX_AMOUNT = Decimal("9999999999999.99")
AMOUNT_TOO_LARGE_KEY = "errors.field.amount_too_large"
_CENT = Decimal("0.01")


def _blank_is_null(value: object) -> object:
    """Text without the space around it, and ``None`` when nothing is left."""
    return (value.strip() or None) if isinstance(value, str) else value


def _stripped(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _collapsed(value: object) -> object:
    return " ".join(value.split()) if isinstance(value, str) else value


def _not_blank(value: str) -> str:
    if not value:
        raise PydanticCustomError(
            "blank", "The text must not be blank", {"message_key": "errors.field.blank"}
        )
    return value


def _hex_color(value: str | None) -> str | None:
    if value is None:
        return None
    match = _HEX_COLOR.fullmatch(value)
    if match is None:
        raise PydanticCustomError(
            "hex_color",
            "A color is written as # and six hexadecimal digits",
            {"message_key": "errors.field.color"},
        )
    return match[1] or match[2]


def _icon_name(value: str | None) -> str | None:
    if value is not None and _ICON_NAME.fullmatch(value) is None:
        raise PydanticCustomError(
            "icon_name",
            "An icon name has only letters, digits, _ and -",
            {"message_key": "errors.field.icon"},
        )
    return value


def _within_column(value: Decimal) -> Decimal:
    """Refuse what ``Numeric(15, 2)`` cannot hold, before the database does."""
    if not -MAX_AMOUNT <= value <= MAX_AMOUNT:
        raise PydanticCustomError(
            "amount_too_large", "The amount is too large", {"message_key": AMOUNT_TOO_LARGE_KEY}
        )
    return value


def _to_cents(value: Decimal) -> Decimal:
    """Rounded half up. The limit comes first: rounding a huge number fails."""
    _within_column(value)
    # Adding zero turns a rounded -0.00 into 0.00.
    return value.quantize(_CENT, rounding=ROUND_HALF_UP) + 0


#: Text without the space around it. Whether it may be empty is its service's rule.
StrippedText = Annotated[str, BeforeValidator(_stripped)]

#: Optional text: stripped, and blank means none. Its length is checked after that.
OptionalText = Annotated[str | None, BeforeValidator(_blank_is_null)]

#: Text that must be there, with every run of space in it one space: a spelling in bank data.
CollapsedText = Annotated[str, BeforeValidator(_collapsed), AfterValidator(_not_blank)]

#: Optional ``#rgb`` or ``#rrggbb``. An opacity after it is dropped.
HexColor = Annotated[str | None, BeforeValidator(_blank_is_null), AfterValidator(_hex_color)]

#: Optional name of a Material icon, such as ``flight``. Its length is checked after that.
IconName = Annotated[str | None, BeforeValidator(_blank_is_null), AfterValidator(_icon_name)]

#: An amount of money, rounded to two places and no larger than its column.
MoneyAmount = Annotated[Decimal, AfterValidator(_to_cents)]

#: An amount of money no larger than its column, with its places as they were sent.
ColumnAmount = Annotated[Decimal, AfterValidator(_within_column)]
