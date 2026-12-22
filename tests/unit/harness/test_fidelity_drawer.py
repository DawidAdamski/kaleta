# SPDX-License-Identifier: AGPL-3.0-or-later
"""The shooter waits for the shell's drawer toggle before setting the drawer.

Plan ``spa-fidelity-drawer``: the SPA draws its shell only after its scripts
load, so ``Shooter._set_drawer`` must not give up on a toggle that is not
there yet right after ``goto``.
"""

from __future__ import annotations

from types import ModuleType

TOGGLE = "[data-drawer-mini-toggle]"
MINI = ".q-drawer--mini"


class _Locator:
    def __init__(self, page: _StubPage, selector: str) -> None:
        self._page = page
        self._selector = selector

    def count(self) -> int:
        self._page.counts.append(self._selector)
        if self._selector == TOGGLE:
            return 1 if self._page.toggle_drawn else 0
        if self._selector == MINI:
            return 1 if self._page.mini else 0
        return 0

    @property
    def first(self) -> _Locator:
        return self

    def click(self) -> None:
        if self._selector != TOGGLE:
            raise AssertionError(f"clicked {self._selector}")
        self._page.clicks += 1
        self._page.mini = not self._page.mini


class _Mouse:
    def move(self, x: float, y: float) -> None:
        del x, y


class _StubPage:
    """A shell that draws its toggle after ``appears_after`` waits (never if None)."""

    def __init__(self, appears_after: int | None, *, mini: bool = False) -> None:
        self._appears_after = appears_after
        self.mini = mini
        self.waits: list[float] = []
        self.counts: list[str] = []
        self.clicks = 0
        self.mouse = _Mouse()

    @property
    def toggle_drawn(self) -> bool:
        return self._appears_after is not None and len(self.waits) >= self._appears_after

    def locator(self, selector: str) -> _Locator:
        return _Locator(self, selector)

    def wait_for_timeout(self, ms: float) -> None:
        self.waits.append(ms)


def test_a_toggle_drawn_after_a_wait_puts_the_drawer_in_mini(fidelity: ModuleType) -> None:
    page = _StubPage(appears_after=5)

    fidelity.Shooter._set_drawer(page, "mini")

    assert page.clicks == 1
    assert page.mini is True


def test_a_toggle_there_at_once_is_used_without_waiting(fidelity: ModuleType) -> None:
    page = _StubPage(appears_after=0)

    fidelity.Shooter._set_drawer(page, "mini")

    assert page.clicks == 1
    assert page.mini is True
    assert fidelity.Shooter.DRAWER_POLL_MS not in page.waits


def test_a_drawer_already_in_state_is_not_clicked(fidelity: ModuleType) -> None:
    page = _StubPage(appears_after=3, mini=True)

    fidelity.Shooter._set_drawer(page, "mini")

    assert page.clicks == 0
    assert page.mini is True


def test_a_shell_without_a_toggle_gives_up_after_the_bounded_wait(fidelity: ModuleType) -> None:
    page = _StubPage(appears_after=None)

    fidelity.Shooter._set_drawer(page, "mini")

    assert page.clicks == 0
    polls = fidelity.Shooter.DRAWER_WAIT_MS // fidelity.Shooter.DRAWER_POLL_MS
    assert page.waits == [fidelity.Shooter.DRAWER_POLL_MS] * polls


def test_no_drawer_state_touches_nothing(fidelity: ModuleType) -> None:
    page = _StubPage(appears_after=0)

    fidelity.Shooter._set_drawer(page, None)

    assert page.counts == []
    assert page.waits == []
    assert page.clicks == 0
