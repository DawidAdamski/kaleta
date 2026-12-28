# SPDX-License-Identifier: AGPL-3.0-or-later
"""The ledger preferences Settings offers, against the ledger's own."""

from __future__ import annotations

from kaleta.schemas.ledger_preferences import DEFAULT_LEDGER_PAGE_SIZE, LEDGER_PAGE_SIZES
from kaleta.views.settings.constants import (
    DEFAULT_TRANSACTIONS_GROUPING,
    DEFAULT_TRANSACTIONS_PAGE_SIZE,
    TRANSACTIONS_GROUPING_CHOICES,
    TRANSACTIONS_PAGE_SIZE_CHOICES,
)


def test_ledger_page_sizes_match_the_in_page_selector() -> None:
    """The Settings default and the ledger's own selector offer the same sizes.

    They are defined in two places (settings constants and the ledger
    preference schema the SPA reads); this guards them against drifting apart.
    """
    assert tuple(TRANSACTIONS_PAGE_SIZE_CHOICES) == LEDGER_PAGE_SIZES
    assert DEFAULT_LEDGER_PAGE_SIZE == DEFAULT_TRANSACTIONS_PAGE_SIZE
    assert DEFAULT_TRANSACTIONS_PAGE_SIZE in TRANSACTIONS_PAGE_SIZE_CHOICES


def test_ledger_grouping_default_is_an_offered_grouping() -> None:
    assert DEFAULT_TRANSACTIONS_GROUPING in TRANSACTIONS_GROUPING_CHOICES
