# SPDX-License-Identifier: AGPL-3.0-or-later
"""Field types that several forms share: what a member may type, and what is kept of it.

For requests only. A response reads what is stored, which may be older than a rule here.
"""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator
from pydantic_core import PydanticCustomError

_HEX_COLOR = re.compile(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})")
#: ``#rrggbb``; a colour picker may add two more digits for the opacity.
_HEX_COLOR_LENGTH = 7


def _blank_is_null(value: object) -> object:
    """Text without the space around it, and ``None`` when nothing is left."""
    return (value.strip() or None) if isinstance(value, str) else value


def _stripped(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _hex_color(value: str | None) -> str | None:
    if value is None:
        return None
    color = value[:_HEX_COLOR_LENGTH] if value.startswith("#") else value
    if _HEX_COLOR.fullmatch(color) is None:
        raise PydanticCustomError(
            "hex_color",
            "A color is written as # and six hexadecimal digits",
            {"message_key": "errors.field.color"},
        )
    return color


#: Text without the space around it. Whether it may be empty is its service's rule.
StrippedText = Annotated[str, BeforeValidator(_stripped)]

#: Optional text: stripped, and blank means none. Its length is checked after that.
OptionalText = Annotated[str | None, BeforeValidator(_blank_is_null)]

#: Optional ``#rgb`` or ``#rrggbb``. An opacity after it is dropped.
HexColor = Annotated[str | None, BeforeValidator(_blank_is_null), AfterValidator(_hex_color)]
