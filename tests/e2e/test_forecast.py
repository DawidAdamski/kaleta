# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Account Balance Forecast.

Maps scenarios from docs/bdd.md — Feature: Account Balance Forecast.
Covers: KAL-FCT-001, KAL-FCT-002, KAL-FCT-003, KAL-FCT-007, KAL-FCT-010,
KAL-FCT-009, KAL-FCT-011, KAL-FCT-013
Page URL: /forecast

``ForecastPage`` holds every selector.
"""

from __future__ import annotations

import datetime
import re

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.e2e.ledger import pick_open_menu_option
from tests.e2e.seed_helpers import (
    delete_planned_transaction,
    seed_account,
    seed_category,
    seed_many_transactions,
    seed_planned_transaction,
)

#: Prophet is slow when installed; the naive projection is not. Either way the
#: page answers on its own, so the wait is for an answer, not for a click.
_RUN_TIMEOUT = 60000

#: For what does not need a forecaster at all — a scenario shifting a result
#: already in hand. Short on purpose: if this ever starts a run again, the
#: test should notice rather than wait it out.
_REDRAW_TIMEOUT = 5000


class ForecastPage:
    """The Forecast page as a member uses it."""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        page.goto(f"{base_url}/forecast")

    def control(self, label: str) -> Locator:
        """The select named by its aria-label.

        Quasar puts the aria-label on the select's inner focus input, which holds
        no text, so this returns the ``.q-select`` around it: clickable, and its
        text is the option shown.
        """
        return self.page.locator(".q-select").filter(
            has=self.page.locator(f'[aria-label="{label}"]')
        )

    def kpi(self, key: str) -> Locator:
        """One of the four figures, by name rather than by its title text."""
        return self.page.locator(f'[data-kpi="{key}"] .k-stat-figure').first

    @property
    def chart(self) -> Locator:
        return self.page.get_by_role("img", name="Balance chart: actual and predicted")

    @property
    def rerun(self) -> Locator:
        return self.page.get_by_role("button", name="Re-run")

    def table(self, title: str) -> Locator:
        """The card under the chart with this title."""
        return self.page.locator(".q-card").filter(has=self.page.get_by_text(title, exact=True))

    def rows(self, title: str) -> Locator:
        return self.table(title).locator(".k-forecast-row")

    def settled_on(self, account: str, horizon_days: int) -> None:
        """Wait until what is on screen answers *this* account and horizon.

        A control change re-runs after a short delay, so a figure can be visible
        and still belong to the previous selection — and both halves of the
        selection matter, since the horizon carries over between tests in the
        shared session. The chart names its account and the predicted card
        carries its horizon's date in `data-as-of`, so both are asked for.
        """
        horizon = (datetime.date.today() + datetime.timedelta(days=horizon_days)).strftime(
            "%d.%m.%Y"
        )
        expect(self.page.get_by_text(f"{account}, actual and predicted balance")).to_be_visible(
            timeout=_RUN_TIMEOUT
        )
        expect(self.page.locator('[data-kpi="predicted"]')).to_have_attribute(
            "data-as-of", re.compile(re.escape(horizon)), timeout=_RUN_TIMEOUT
        )

    def figure(self, key: str) -> float:
        """The figure as a number — "+1,234.56 zł" is prose until it is parsed."""
        text = self.kpi(key).inner_text()
        return float(text.replace("zł", "").replace(",", "").replace("±", "").replace(" ", ""))

    def choose_account(self, option: str) -> None:
        # Scanned from the top: a select holding a remembered account opens its
        # menu scrolled to it, and with the suite's hundreds of accounts the
        # virtual list has not rendered "All accounts" at the top.
        self.control("Account").click()
        pick_open_menu_option(self.page, option)

    def choose_horizon(self, option: str) -> None:
        """The horizon is three buttons, not a menu (artboard `3a`)."""
        self.page.get_by_role("button", name=option, exact=True).click()

    def add_scenario(self, label: str, when: str, amount: str) -> None:
        self.page.get_by_text("Add scenario", exact=True).click()
        dialog = self.page.get_by_role("dialog")
        dialog.get_by_label("Label").fill(label)
        dialog.locator('input[type="date"]').fill(when)
        dialog.get_by_label("Amount (zł; negative for expenses)").fill(amount)
        dialog.get_by_role("button", name="Save").click()

    def remove_scenario(self, label: str) -> None:
        self.page.locator(f'[aria-label="Remove scenario {label}"]').click()


# ---------------------------------------------------------------------------
# Scenario: the page runs its own baseline on load
# ---------------------------------------------------------------------------


def test_the_forecast_runs_without_being_asked(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-010

    The page used to open as an empty frame behind a Run button — a question
    the user had already answered by navigating here.
    """
    acc_id = seed_account("PKO Forecast OnLoad E2E")
    cat_id = seed_category("Forecast OnLoad Cat E2E")
    seed_many_transactions(acc_id, cat_id, n_days=120)

    # Chosen on a first visit, so the account is this test's own and the page
    # is remembered as such. Nothing is clicked after the reload below.
    forecast = ForecastPage(page, base_url)
    forecast.choose_account("PKO Forecast OnLoad E2E")
    expect(forecast.kpi("predicted")).to_be_visible(timeout=_RUN_TIMEOUT)

    page.reload()

    # A chart and its four figures, with no click between the reload and here.
    for key in ("balance_today", "predicted", "change", "confidence"):
        expect(forecast.kpi(key)).to_be_visible(timeout=_RUN_TIMEOUT)
    expect(forecast.chart.first).to_be_visible(timeout=10000)

    # And no Run button at all: under the naive model (this suite's, see
    # KAL-FCT-009) every change runs again by itself. Prophet's is KAL-FCT-012.
    expect(forecast.rerun).to_have_count(0)


def test_the_four_figures_stand_above_the_chart(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-010"""
    acc_id = seed_account("PKO Forecast Kpis E2E")
    cat_id = seed_category("Forecast Kpis Cat E2E")
    seed_many_transactions(acc_id, cat_id, n_days=120)

    forecast = ForecastPage(page, base_url)
    forecast.choose_account("PKO Forecast Kpis E2E")

    # By `data-kpi`, not by title text: "Predicted", "Change" and
    # "Confidence" all appear again in the legend and the table below.
    for key in ("balance_today", "predicted", "change", "confidence"):
        expect(forecast.kpi(key)).to_be_visible(timeout=_RUN_TIMEOUT)

    chart = forecast.chart.first
    expect(chart).to_be_visible(timeout=10000)

    # Above the chart, which is what "above" means.
    figures = page.locator('[data-kpi="predicted"]').first.bounding_box()
    chart_box = chart.bounding_box()
    assert figures is not None and chart_box is not None
    assert figures["y"] + figures["height"] <= chart_box["y"], (figures, chart_box)


# ---------------------------------------------------------------------------
# Scenario: Run a 30-day forecast for a single account
# ---------------------------------------------------------------------------


def test_run_30_day_forecast_single_account(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-001"""
    acc_id = seed_account("PKO Forecast 30d E2E")
    cat_id = seed_category("Forecast Expense 30d E2E")
    seed_many_transactions(acc_id, cat_id, n_days=120)

    forecast = ForecastPage(page, base_url)
    forecast.choose_account("PKO Forecast 30d E2E")
    forecast.choose_horizon("30d")

    # The scenario asks for a chart and a predicted balance, so the test asks
    # for those and not for "either that or a warning" — and for *this*
    # selection's, not a previous test's still on screen.
    forecast.settled_on("PKO Forecast 30d E2E", 30)
    expect(forecast.kpi("confidence")).to_be_visible()
    expect(forecast.chart.first).to_be_visible(timeout=10000)


# ---------------------------------------------------------------------------
# Scenario: Run a 90-day forecast
# ---------------------------------------------------------------------------


def test_run_90_day_forecast(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-002"""
    acc_id = seed_account("PKO Forecast 90d E2E")
    cat_id = seed_category("Forecast Expense 90d E2E")
    seed_many_transactions(acc_id, cat_id, n_days=120)

    forecast = ForecastPage(page, base_url)
    forecast.choose_account("PKO Forecast 90d E2E")
    forecast.choose_horizon("90d")

    # "Extends 90 days past the last balance it knows" — the horizon the
    # figure is dated at. `seed_many_transactions` posts one today, so here
    # that last balance is today's and the horizon is today + 90.
    forecast.settled_on("PKO Forecast 90d E2E", 90)


# ---------------------------------------------------------------------------
# Scenario: Run a forecast for All accounts combined
# ---------------------------------------------------------------------------


def test_run_forecast_all_accounts(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-003"""
    forecast = ForecastPage(page, base_url)

    # Chosen, not assumed: the page remembers the last account across visits
    # (that is what `forecast_account` is for), so "All accounts" is the
    # default only until someone picks something else.
    forecast.choose_account("All accounts")

    expect(forecast.control("Account")).to_contain_text("All accounts", timeout=5000)

    # Every account's history at once is more than enough to forecast, so
    # this asserts the figures rather than "those or a warning" — all four of
    # them, which is what the scenario claims.
    for key in ("balance_today", "predicted", "change", "confidence"):
        expect(forecast.kpi(key)).to_be_visible(timeout=_RUN_TIMEOUT)
    # And the chart they stand above names the selection they belong to.
    # (The select's own value says the same thing, which is why that is not
    # what this asserts.)
    expect(page.get_by_text("All accounts, actual and predicted balance")).to_be_visible(
        timeout=10000
    )
    expect(forecast.chart.first).to_be_visible(timeout=10000)


# ---------------------------------------------------------------------------
# Scenario: Warning shown when history is insufficient
# ---------------------------------------------------------------------------


def test_warning_shown_for_insufficient_history(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-007"""
    acc_id = seed_account("New Acct Forecast Insuf E2E")
    cat_id = seed_category("Forecast Insuf Cat E2E")
    seed_many_transactions(acc_id, cat_id, n_days=7)

    forecast = ForecastPage(page, base_url)
    forecast.choose_account("New Acct Forecast Insuf E2E")

    # A seven-day account never reaches the forecaster's slow path — it is
    # turned away for want of history — so this does not need the long wait.
    expect(page.get_by_text("Insufficient transaction history for forecasting.")).to_be_visible(
        timeout=30000
    )
    # And no chart is displayed — the figures go with it.
    expect(forecast.chart).to_have_count(0)
    expect(page.locator("[data-kpi]")).to_have_count(0)


# ---------------------------------------------------------------------------
# Scenario: the figures include the scenario shifts the chart draws
# ---------------------------------------------------------------------------


def test_a_scenario_moves_the_predicted_figure(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-011, KAL-FCT-013

    The figures are read off the same series the chart is drawn from, so a
    what-if that lifts the line lifts them by exactly as much. The prototype
    recomputed them from the raw forecast, and they disagreed with the
    picture beside them.
    """
    acc_id = seed_account("PKO Forecast Scenario E2E")
    cat_id = seed_category("Forecast Scenario Cat E2E")
    seed_many_transactions(acc_id, cat_id, n_days=120)

    forecast = ForecastPage(page, base_url)
    forecast.choose_account("PKO Forecast Scenario E2E")
    forecast.choose_horizon("60d")
    # The 60-day run has to have landed before the baseline is read: a run
    # for the previous test's horizon can still be on screen, and its figures
    # would move for a reason that is not the scenario.
    forecast.settled_on("PKO Forecast Scenario E2E", 60)

    before_predicted = forecast.figure("predicted")
    before_change = forecast.figure("change")
    before_confidence = forecast.figure("confidence")
    before_text = forecast.kpi("predicted").inner_text()

    # KAL-FCT-013 is a claim about what does *not* happen, so it is watched
    # for rather than checked after the fact: a forecast run always renders
    # the skeleton, and this records the skeleton ever entering the DOM.
    page.evaluate(
        """() => {
            window.__sawSkeleton = !!document.querySelector('.q-skeleton');
            new MutationObserver(() => {
                if (document.querySelector('.q-skeleton')) window.__sawSkeleton = true;
            }).observe(document.body, {childList: true, subtree: true});
        }"""
    )

    # A windfall a week from now: `seed_many_transactions` posts one today,
    # so the forecast runs from tomorrow and today + 7 is a point on it.
    # (`apply_scenarios` keys deltas by exact date — a date with no point
    # shifts nothing, which is why the dialog reads its own default off the
    # forecast rather than off the calendar.)
    when = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
    # A what-if without a label is refused at its field, and changes nothing.
    forecast.add_scenario("   ", when, "5000")
    expect(
        forecast.page.get_by_role("dialog").get_by_text("This must not be blank.")
    ).to_be_visible()
    forecast.page.keyboard.press("Escape")
    expect(forecast.page.get_by_role("dialog")).to_have_count(0)
    expect(forecast.kpi("predicted")).to_have_text(before_text)

    forecast.add_scenario("Bonus E2E", when, "5000")

    expect(forecast.kpi("predicted")).not_to_have_text(before_text, timeout=_REDRAW_TIMEOUT)
    assert forecast.figure("predicted") == pytest.approx(before_predicted + 5000, abs=0.01)
    assert forecast.figure("change") == pytest.approx(before_change + 5000, abs=0.01)
    # The interval moved with the line, so the ± did not move at all.
    assert forecast.figure("confidence") == pytest.approx(before_confidence, abs=0.01)

    # KAL-FCT-013: the skeleton never appeared, so no forecast was run —
    # `apply_scenarios` shifted the result already in hand.
    assert page.evaluate("() => window.__sawSkeleton") is False

    # Take it away again — both so the figure comes back, and so the scenario
    # does not follow the session into the next test.
    forecast.remove_scenario("Bonus E2E")
    expect(forecast.kpi("predicted")).to_have_text(before_text, timeout=_REDRAW_TIMEOUT)
    # "Every figure is what it was" — all of them, not just the one.
    assert forecast.figure("change") == pytest.approx(before_change, abs=0.01)
    assert forecast.figure("confidence") == pytest.approx(before_confidence, abs=0.01)


# ---------------------------------------------------------------------------
# Scenario: Fallback projection when Prophet is not installed
# ---------------------------------------------------------------------------


def test_the_fallback_projection_is_a_footnote_not_a_banner(page: Page, base_url: str) -> None:
    """Covers: KAL-FCT-009

    This repo's dev environment has no Prophet, which is exactly the
    environment the scenario describes — so it is checked rather than taken
    on trust. Artboard 3a demotes the amber banner to a footnote: the simple
    projection still works, and the page is not an error page.

    **Precondition: Prophet is not installed.** That is true of CI and of a
    plain ``uv sync --group dev``, and false under ``uv sync --extra
    forecast``. Running the suite with the forecast extra — which the owner's
    manual KAL-FCT-012 pass needs — turns this test red, correctly: with
    Prophet there is no footnote and the preset toggle is on screen. Read a
    failure here as "the extra is installed", not as a regression.
    """
    acc_id = seed_account("PKO Forecast Fallback E2E")
    cat_id = seed_category("Forecast Fallback Cat E2E")
    seed_many_transactions(acc_id, cat_id, n_days=120)

    forecast = ForecastPage(page, base_url)
    forecast.choose_account("PKO Forecast Fallback E2E")
    forecast.settled_on("PKO Forecast Fallback E2E", 60)

    # The footnote and its link, under the chart's own title.
    expect(
        page.get_by_text("Prophet isn't installed, so this uses the seasonal-naive forecaster.")
    ).to_be_visible()
    expect(page.get_by_role("link", name="How to enable Prophet")).to_be_visible()
    # Not the banner it replaced.
    expect(page.locator(".bg-amber-1")).to_have_count(0)

    # The Prophet-only preset toggle is not on the page at all.
    for preset in ("Conservative", "Baseline", "Optimistic"):
        expect(page.get_by_text(preset, exact=True)).to_have_count(0)

    # And there is still a forecast: a chart, and the figures over it.
    expect(forecast.chart.first).to_be_visible(timeout=10000)
    expect(forecast.kpi("confidence")).to_be_visible()


# ---------------------------------------------------------------------------
# The two tables under the chart (artboard 3a)
# ---------------------------------------------------------------------------


def test_the_next_days_and_the_planned_items_stand_under_the_chart(
    page: Page, base_url: str
) -> None:
    """Covers: KAL-FCT-001

    The first two weeks of the prediction, day by day, and what is planned in
    the period: the plans are already inside the prediction.
    """
    acc_id = seed_account("PKO Forecast Tables E2E")
    cat_id = seed_category("Forecast Tables Rent E2E")
    seed_many_transactions(acc_id, cat_id, n_days=120)
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    plan = seed_planned_transaction(
        "Czynsz Forecast E2E", 2400.0, acc_id, category_id=cat_id, start_date=tomorrow
    )
    try:
        forecast = ForecastPage(page, base_url)
        forecast.choose_account("PKO Forecast Tables E2E")
        forecast.choose_horizon("30d")
        forecast.settled_on("PKO Forecast Tables E2E", 30)

        expect(forecast.rows("Next 14 days")).to_have_count(14)
        planned = forecast.rows("Planned in this period")
        expect(planned).to_have_count(1)
        expect(planned.first).to_contain_text(tomorrow.strftime("%d.%m"))
        expect(planned.first).to_contain_text("Czynsz Forecast E2E")
        expect(planned.first).to_contain_text("Forecast Tables Rent E2E")
        expect(planned.first).to_contain_text("-2 400.00")
    finally:
        delete_planned_transaction(plan)
