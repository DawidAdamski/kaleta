# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every artboard knows its SPA side before the wave that ports its screen.

Plan ``spa-fidelity-artboards``: no ported route may stop ``shoot`` or
``check`` for want of ``spa_sources``. Budget Plan (``2c``) moves into a tab of
``/budgets``, so it is shot at another route once that one is ported.
"""

from __future__ import annotations

from pathlib import Path
from types import ModuleType

import pytest

from kaleta import spa

SPA_SIDE = {
    "1c": (("web/src/screens/dashboard",), "rest_pointer"),
    "1d": (("web/src/screens/dashboard",), "rest_pointer"),
    "1f": (("web/src/screens/dashboard",), "rest_pointer"),
    "2a": (("web/src/screens/transactions", "web/src/components"), "ledger_spa"),
    "2b": (("web/src/screens/budgets",), "realization_tab"),
    "2c": (("web/src/screens/budgets",), "plan_tab_spa"),
    "2d": (("web/src/screens/import",), "import_mapping"),
    "3a": (("web/src/screens/forecast",), "rest_pointer"),
    "3b": (("web/src/screens/net-worth",), "rest_pointer"),
    "3c": (("web/src/screens/payment-calendar",), "calendar_day"),
    "3d": (("web/src/screens/wizard",), "wizard_setup_open_spa"),
    "3e": (("web/src/screens/reports",), "report_run"),
    "3f": (("web/src/screens/login",), "login_error"),
}


def test_every_artboard_has_spa_sources_and_a_hook_that_exists(fidelity: ModuleType) -> None:
    for artboard in fidelity.ARTBOARDS:
        assert artboard.spa_sources, f"{artboard.id} has no spa_sources"
        assert callable(getattr(fidelity.Shooter, f"_prepare_{artboard.spa_prepare}", None)), (
            f"{artboard.id}: no hook {artboard.spa_prepare}"
        )


def test_the_spa_side_is_the_one_the_plan_names(fidelity: ModuleType) -> None:
    assert {a.id: (a.spa_sources, a.spa_prepare) for a in fidelity.ARTBOARDS} == SPA_SIDE


def test_no_artboard_stops_once_every_route_is_ported(
    fidelity: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    routes = tuple(a.spa_route or a.route for a in fidelity.ARTBOARDS)
    monkeypatch.setattr(spa, "PORTED_PATHS", routes)

    for artboard in fidelity.ARTBOARDS:
        assert artboard.all_sources() == (*fidelity.SPA_SHELL_SOURCES, *artboard.spa_sources)
        assert artboard.active_prepare() == artboard.spa_prepare


def test_budget_plan_stays_on_nicegui_until_budgets_is_ported(
    fidelity: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spa, "PORTED_PATHS", ("/transactions",))
    plan = fidelity.BY_ID["2c"]

    assert plan.is_ported() is False
    assert plan.active_route() == "/budget-plan"
    assert plan.active_prepare() is None
    assert plan.all_sources() == (*fidelity.SHELL_SOURCES, "src/kaleta/views/budget_plan")


class _ShotPage:
    """Records where ``_shoot_one`` goes and what the hook clicks, then stops it."""

    def __init__(self) -> None:
        self.log: list[str] = []
        self.mouse = self

    def set_viewport_size(self, size: dict[str, int]) -> None:
        del size

    def goto(self, url: str) -> None:
        self.log.append(f"goto {url}")

    def locator(self, selector: str) -> _ShotPage:
        del selector
        return self

    def count(self) -> int:
        return 1

    def get_by_role(self, role: str, *, name: str, exact: bool = False) -> _ShotPage:
        self.log.append(f"{role} {name!r} exact={exact}")
        return self

    def click(self) -> None:
        self.log.append("click")

    def move(self, x: float, y: float) -> None:
        del x, y

    def wait_for_timeout(self, ms: float) -> None:
        del ms

    def wait_for_load_state(self, state: str) -> None:
        raise _ShutterError(state)


class _ShutterError(Exception):
    """The page is ready to be photographed; the rest needs a browser."""


def test_a_ported_budget_plan_is_shot_on_the_plan_tab_of_budgets(
    fidelity: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(spa, "PORTED_PATHS", ("/budgets",))
    monkeypatch.setattr(fidelity, "SHOT_DIR", tmp_path)
    page = _ShotPage()

    with pytest.raises(_ShutterError):
        fidelity.Shooter(None, "http://app.test")._shoot_one(page, fidelity.BY_ID["2c"])

    assert page.log == ["goto http://app.test/budgets", "tab 'Plan' exact=True", "click"]


class _WizardPage:
    """The SPA wizard: nothing is drawn until the setup section is waited for."""

    def __init__(self, *, expanded: bool) -> None:
        self.drawn = False
        self.expanded = expanded
        self.clicks = 0
        self.mouse = self

    def locator(self, selector: str) -> _WizardLocator:
        return _WizardLocator(self, selector)

    def wait_for_load_state(self, state: str) -> None:
        del state

    def wait_for_timeout(self, ms: float) -> None:
        del ms

    def move(self, x: float, y: float) -> None:
        del x, y


class _WizardLocator:
    def __init__(self, page: _WizardPage, selector: str) -> None:
        self._page = page
        self._selector = selector

    @property
    def first(self) -> _WizardLocator:
        return self

    def is_visible(self) -> bool:
        return self._page.drawn and self._page.expanded

    def wait_for(self, *, timeout: float) -> None:
        del timeout
        if self._selector == '[data-section="setup"]':
            self._page.drawn = True
        elif not self.is_visible():
            raise AssertionError(f"{self._selector} never became visible")

    def click(self) -> None:
        self._page.clicks += 1
        self._page.expanded = not self._page.expanded


@pytest.mark.parametrize(("expanded", "clicks"), [(True, 0), (False, 1)])
def test_the_spa_wizard_is_shot_with_setup_open(
    fidelity: ModuleType, expanded: bool, clicks: int
) -> None:
    page = _WizardPage(expanded=expanded)

    fidelity.Shooter._prepare_wizard_setup_open_spa(page)

    assert page.expanded is True
    assert page.clicks == clicks
