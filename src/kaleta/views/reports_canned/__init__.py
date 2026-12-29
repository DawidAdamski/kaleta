# SPDX-License-Identifier: AGPL-3.0-or-later
"""Canned financial reports — landing page + per-report sub-routes."""

from __future__ import annotations

from kaleta.views.reports_canned import (
    net_worth_statement,
)


def register() -> None:
    net_worth_statement.register()
