# SPDX-License-Identifier: AGPL-3.0-or-later
"""The day a budget month starts on, as this browser's session storage keeps it.

Settings (NiceGUI) writes the key; the Budgets page asks the API which month is the
current one, so the rule that reads it is ``budget_service.budget_period_for_date``.
"""

from __future__ import annotations

from nicegui import app

from kaleta.services.budget_service import DEFAULT_MONTH_START_DAY, month_start_day

__all__ = ["BudgetMonthStore"]

START_DAY_KEY = "budget_month_start_day"


class BudgetMonthStore:
    """Reads the start day of a budget month from ``app.storage.user``."""

    @staticmethod
    def start_day() -> int:
        return month_start_day(app.storage.user.get(START_DAY_KEY, DEFAULT_MONTH_START_DAY))
