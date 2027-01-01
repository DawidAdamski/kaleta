# SPDX-License-Identifier: AGPL-3.0-or-later
"""What Settings' General, Appearance and Features tabs may write, and what it means.

The ranges are the ones the old Settings page offered in its widgets; the readers
that clean up a stored value are in the services (``month_start_day``,
``duplicate_window_days``, ``auto_merge_threshold``, …), and a unit test holds the
two together.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Final

from pydantic import AfterValidator, BeforeValidator, Field
from pydantic_core import PydanticCustomError

from kaleta.i18n import available_languages
from kaleta.schemas.account import OFFERED_CURRENCIES

__all__ = [
    "TRANSFER_TOLERANCE_MAX",
    "AutoMergeThreshold",
    "BudgetMonthStartDay",
    "DetectorDays",
    "DuplicateDays",
    "InterfaceLanguage",
    "OfferedCurrency",
    "OverdueDays",
    "PayeeDistance",
    "TransferPairingDays",
    "TransferTolerance",
]

TRANSFER_TOLERANCE_MAX: Final = Decimal("100")


def _not_a_bool(value: object) -> object:
    """``true`` equals ``1`` in Python, so a number field would take it for one."""
    if isinstance(value, bool):
        raise ValueError("A number is needed, not true or false")
    return value


def _shipped_language(value: str) -> str:
    if value not in available_languages():
        raise PydanticCustomError(
            "unknown_language",
            "This language is not available.",
            {"message_key": "errors.session.unknown_language"},
        )
    return value


def _offered_currency(value: str) -> str:
    if value not in OFFERED_CURRENCIES:
        raise PydanticCustomError(
            "unknown_currency",
            "This currency is not offered.",
            {"message_key": "errors.session.unknown_currency"},
        )
    return value


InterfaceLanguage = Annotated[str, Field(strict=True), AfterValidator(_shipped_language)]
OfferedCurrency = Annotated[str, Field(strict=True), AfterValidator(_offered_currency)]
_Whole = Annotated[int, BeforeValidator(_not_a_bool), Field(strict=True)]
BudgetMonthStartDay = Annotated[_Whole, Field(ge=1, le=28)]
PayeeDistance = Annotated[_Whole, Field(ge=1, le=5)]
DuplicateDays = Annotated[_Whole, Field(ge=30, le=1825)]
DetectorDays = Annotated[_Whole, Field(ge=30, le=1825)]
OverdueDays = Annotated[_Whole, Field(ge=1, le=180)]
TransferPairingDays = Annotated[_Whole, Field(ge=0, le=30)]
#: Up to 100.00 in the currency, two places at most.
TransferTolerance = Annotated[
    Decimal,
    BeforeValidator(_not_a_bool),
    Field(ge=0, le=TRANSFER_TOLERANCE_MAX, max_digits=5, decimal_places=2),
]
#: The confidence at which a merge scan merges payees on its own, in hundredths.
AutoMergeThreshold = Annotated[
    float,
    BeforeValidator(_not_a_bool),
    Field(ge=0.80, le=0.99),
    AfterValidator(lambda value: round(value, 2)),
]
