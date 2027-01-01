# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the import page's three preferences mean, whatever a session kept.

Settings writes them into the browser's session storage; the session answers
them to the page (``GET /api/v1/session``). A value an older build left, or a
hand edit, is read as the nearest one Settings offers, or as the default.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from kaleta.schemas.transfer_pair import MAX_TRANSFER_AMOUNT_TOLERANCE
from kaleta.services.transaction_service import (
    DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
    DEFAULT_TRANSFER_PAIRING_DAYS,
)

__all__ = [
    "DEFAULT_IMPORT_SKIP_DUPLICATES",
    "MAX_TRANSFER_AMOUNT_TOLERANCE",
    "MAX_TRANSFER_PAIRING_DAYS",
    "ImportPreferences",
]

#: Skip duplicates starts ticked on a new file.
DEFAULT_IMPORT_SKIP_DUPLICATES = True
#: The widest pairing window Settings offers, in days.
MAX_TRANSFER_PAIRING_DAYS = 30


class ImportPreferences:
    """Reads each stored value as Settings means it (``schemas/settings_preferences``)."""

    @staticmethod
    def skip_duplicates_default(stored: object) -> bool:
        return DEFAULT_IMPORT_SKIP_DUPLICATES if stored is None else bool(stored)

    @staticmethod
    def pairing_days(stored: object) -> int:
        if not isinstance(stored, (int, float, str)):
            return DEFAULT_TRANSFER_PAIRING_DAYS
        try:
            days = int(stored)
        except (ValueError, OverflowError):
            return DEFAULT_TRANSFER_PAIRING_DAYS
        return max(0, min(MAX_TRANSFER_PAIRING_DAYS, days))

    @staticmethod
    def amount_tolerance(stored: object) -> Decimal:
        if not isinstance(stored, (int, float, str, Decimal)):
            return DEFAULT_TRANSFER_AMOUNT_TOLERANCE
        try:
            value = Decimal(str(stored))
        except InvalidOperation:
            return DEFAULT_TRANSFER_AMOUNT_TOLERANCE
        if not value.is_finite():
            return DEFAULT_TRANSFER_AMOUNT_TOLERANCE
        return max(Decimal("0"), min(MAX_TRANSFER_AMOUNT_TOLERANCE, value))
