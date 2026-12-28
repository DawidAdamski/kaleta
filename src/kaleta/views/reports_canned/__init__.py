# SPDX-License-Identifier: AGPL-3.0-or-later
"""Canned financial reports — landing page + per-report sub-routes."""

from __future__ import annotations

from kaleta.views.reports_canned import (
    budget_variance,
    largest_transactions,
    money_flow,
    net_worth_statement,
    spending_by_category,
    top_merchants,
)


def register() -> None:
    budget_variance.register()
    spending_by_category.register()
    top_merchants.register()
    largest_transactions.register()
    net_worth_statement.register()
    money_flow.register()
