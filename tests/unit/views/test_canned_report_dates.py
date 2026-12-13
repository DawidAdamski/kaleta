# SPDX-License-Identifier: AGPL-3.0-or-later
"""Canned-report date inputs only accept whole dates.

Clearing "Date from" on Top merchants, Spending by category or a custom Money
flow period used to reach ``date.fromisoformat("")`` and crash the load.
"""

from __future__ import annotations

import pytest

from kaleta.views.reports_canned.scaffold import iso_date_or_none


def test_a_whole_iso_date_is_kept() -> None:
    assert iso_date_or_none("2026-11-17") == "2026-11-17"


@pytest.mark.parametrize("value", ["", None, "2026-11", "17.11.2026", "2026-02-30", 20261117])
def test_anything_else_is_not_a_date(value: object) -> None:
    assert iso_date_or_none(value) is None
