# SPDX-License-Identifier: AGPL-3.0-or-later
"""Replica tests drive real app processes through Playwright's sync API."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _session_pool_per_test() -> None:
    """Overrides the suite's async one: Playwright's sync API owns the test thread's loop.

    No replica test opens the suite's session pool; the database is prepared in
    a worker thread (``tests.e2e.conftest.prepare_e2e_database``).
    """
