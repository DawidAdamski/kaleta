# SPDX-License-Identifier: AGPL-3.0-or-later
"""How far back the session-start auto-post looks, whatever Settings kept."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, ClassVar
from unittest.mock import MagicMock

import pytest

from kaleta.views import auto_post


class _Planned:
    """Stands in for ``PlannedTransactionService``: remembers the window it was given."""

    windows: ClassVar[list[int]] = []

    def __init__(self, _session: object) -> None:
        pass

    async def post_due(self, *, lookback_days: int) -> list[object]:
        self.windows.append(lookback_days)
        return []


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    bucket: dict[str, Any] = {"auto_post_due_on_startup": True}
    monkeypatch.setattr(auto_post.app, "storage", MagicMock(user=bucket))
    monkeypatch.setattr(auto_post, "is_authenticated", lambda: True)
    monkeypatch.setattr(auto_post, "PlannedTransactionService", _Planned)

    async def _with_session(work: Callable[[object], Awaitable[int]]) -> int:
        return await work(None)

    monkeypatch.setattr(auto_post, "with_session", _with_session)
    _Planned.windows = []
    return bucket


@pytest.mark.parametrize(
    ("kept", "window"),
    [
        (14, 14),
        ("45", 45),
        (180, 180),
        (400, 180),
        (0, 30),
        (-5, 30),
        (None, 30),
        ("soon", 30),
        (True, 30),
    ],
)
async def test_the_window_is_the_kept_one_within_its_range(
    stored: dict[str, Any], kept: object, window: int
) -> None:
    if kept is not None:
        stored["payment_calendar_overdue_days"] = kept
    await auto_post.maybe_auto_post_due()
    assert _Planned.windows == [window]


async def test_nothing_is_posted_while_the_switch_is_off(stored: dict[str, Any]) -> None:
    stored["auto_post_due_on_startup"] = False
    await auto_post.maybe_auto_post_due()
    assert _Planned.windows == []


async def test_it_runs_once_per_session(stored: dict[str, Any]) -> None:
    await auto_post.maybe_auto_post_due()
    await auto_post.maybe_auto_post_due()
    assert _Planned.windows == [30]
