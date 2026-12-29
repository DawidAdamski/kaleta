---
plan_id: spa-insight-wave-a
title: Port the insight screens, wave A (the reports)
area: frontend
effort: large
status: archived
archived_at: 2026-12-29
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the insight screens, wave A

Parent: [spa-screens-insight](../spa-screens-insight.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/insight.md`.

## Intent

The insight group has 18 pages on NiceGUI. It goes out in two pull requests,
as planning did: this wave takes the report landing page and the ready-made
reports; wave B takes the dashboard, net worth (with the net-worth statement
merged into it), investments, credit, the credit calculator and the report
builder. Each report moves to the Vue SPA over `/api/v1`, its rules move to
services, its NiceGUI view is deleted, and its end-to-end tests are ported or
written.

## Screens and lanes

The reports share one frame (title, period controls, export, chart and table
area). Lane R1 builds it first, with the landing page and one report; lanes R2
to R4 start from the branch once R1 is merged, so that every report uses the
same frame. One agent per lane, each in its own worktree with its own
PostgreSQL, at most three lane databases at once beside `kaleta-testpg`.

- **R1 frame, landing and income statement**: the shared report frame in
  `web/src/screens/reports/`; `/reports` (the catalog); `/reports/income-statement`
  with the loan lines of KAL-DBT-004. The owner chose to merge `/reports/cash-flow` into
  it: `/reports/cash-flow` becomes a 302 to the income statement for
  one release, as `/budget-plan` did.
- **R2 flows and spending**: `/reports/money-flow` (the Sankey, KAL-FLW),
  `/reports/spending-by-category`, `/reports/top-merchants`.
- **R3 rates and years**: `/reports/savings-rate`, `/reports/yoy`,
  `/reports/ytd-summary`.
- **R4 lists**: `/reports/largest-transactions`, `/reports/budget-variance`
  (kept as its own report, as the owner decided).

`/reports/net-worth-statement` is not in this wave: the owner merged it into
`/net-worth`, which moves in wave B, and its CSV export moves there too.

## Scope

- In: the pages above; the API they need, with integration tests; their rules
  moved into services; their views deleted; their e2e tests ported, and one
  e2e test for each report that has none; the cash-flow redirect.
- Not in scope: new reports or charts beyond what each page draws today; the
  report builder; the net-worth statement; the dashboard's report widgets.

## Acceptance criteria

- `test ! -e src/kaleta/views/reports_canned/landing.py`
- `test ! -e src/kaleta/views/reports_canned/income_statement.py`
- `test ! -e src/kaleta/views/reports_canned/cash_flow.py`
- `test ! -e src/kaleta/views/reports_canned/money_flow.py`
- `test ! -e src/kaleta/views/reports_canned/spending_by_category.py`
- `test ! -e src/kaleta/views/reports_canned/top_merchants.py`
- `test ! -e src/kaleta/views/reports_canned/savings_rate.py`
- `test ! -e src/kaleta/views/reports_canned/yoy.py`
- `test ! -e src/kaleta/views/reports_canned/ytd_summary.py`
- `test ! -e src/kaleta/views/reports_canned/largest_transactions.py`
- `test ! -e src/kaleta/views/reports_canned/budget_variance.py`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the reports on the trial app and accepts their look and behaviour.

## BDD

The scenarios keep their ids and meaning. Reports without a page scenario get
one each (KAL-RPT), tagged `@automated` when its e2e test passes. Where the
inventory found a page that does something its description does not say, the
default below applies and is listed in the Implementation notes.

## Open questions

- Amounts: the old reports print "zł" whatever the currency. Default: the
  member's default currency through `money.ts`, as every ported screen does.
- Largest transactions shows income and loan rows although it promises the
  biggest expenses. Default: expenses only, future-dated rows left out, and each
  row links to the transaction in the ledger.
- Year over year colours an income drop green. Default: a drop in income reads as
  bad, a drop in expenses as good.
- Savings rate: the 20% line probably never draws. Default: draw it.
- A period that ends before it starts, or longer than 366 days: the API answers
  422. Default: the page says so at the period controls, not as an empty report.
- Budget variance keys budgets by category name, so two categories with one name
  share a plan. Default: key by category id. Its month stays the calendar month,
  and the page says so.
- The money-flow net figure leaves loans out while its surplus node counts them.
  Default: the API returns the loan money and the page shows it beside the net.

## Implementation notes

(filled in as work progresses; each lane writes under its own heading)

### Lane R1 notes

- **The frame** is `web/src/screens/reports/ReportFrame.vue`; the comment at its
  top says how a report uses it. Its parts: `PeriodControls`, `ReportFigure`,
  `ReportChart` (the chart library loads with the first chart), `ReportTable`
  (a `cell-<key>` slot for a link), `ReportRow`, and `period.ts`, `csv.ts`,
  `reportChart.ts` (`themed`, as `chart_utils.apply_dark` did), `parts.ts`.
- **Periods come from the API.** `GET /reports/period` gives this month, this
  year, the range a report opens on (the 1st of the month to today) and the years
  on offer: every year from the first transaction's to the last's, and this year
  (`ReportService.periods`; a year with no transaction between them is offered
  too). That replaces the
  current year and five back of four views. A range has both days included; the
  endpoint refuses a reversed or over-366-day one through `check_report_range`,
  with `field: "end"`, and the frame shows it under the field, keeping the report
  away instead of drawing an empty one (Open-question default). The two range
  endpoints already answer that way. When R1 was written they took an exclusive
  `end`; lane R2 since gave them `last` (both days included), see its notes.
- **Currency:** `GET /session` names the currency Settings chose (`currency`,
  one of the offered ones, else PLN); the frame hands it to the report, and
  amounts read `1,234.50 PLN` instead of `zł` (Open-question default).
  `test_debt_tracking.py` changed its row name from `zł` to `PLN` for it.
- **CSV in the browser:** a `data:` link with a byte-order mark, built from what
  the API answered, as the old pages built it in Python. The API does not
  translate, and the headers were in the member's language. The button is a link
  now, so the e2e test finds it by role link.
- **Income statement:** the API answers `loans`, the non-zero loan lines, lent
  first (KAL-DBT-004). A month with no income, expense or loan line shows the
  empty state and no export, where the old page showed zeros and two empty
  tables. Long category names wrap in the tables; on the old page they pushed
  the amount out of sight. The bars are stacked, one per category; the old ones
  stood half a bar off, beside an empty one. The axis names are cut at 120px.
- **Cash flow:** `/reports/cash-flow` answers 302 to the income statement
  (`MOVED_PATHS`), for one release; the library lists no card for it;
  `ReportService.cash_flow_statement` and its six i18n keys went with the view.
  KAL-RPT-015.
- **Library:** the catalog moved to `web/src/screens/reports/catalog.ts`; the
  NiceGUI `catalog.py` went with the landing page. "Open Builder" is a link now,
  not a button. The accent text that failed contrast on `/reports` is gone: the
  entry left `KNOWN` in `test_accessibility.py` because axe no longer finds it,
  which shrinks the list and loosens nothing.
- **Tests that used `/reports` as a NiceGUI page** (`test_spa_shell.py`,
  `test_navigation.py`) use `/import` now.
- **New scenarios:** KAL-RPT-013 (the library), KAL-RPT-014 (the income
  statement of a month), KAL-RPT-015 (the cash-flow address).

### Lane R4 notes

- **Largest transactions** reads `GET /reports/largest-transactions?days&limit`
  (`ReportService.largest_expenses`): expenses only, dated from `days` before
  today up to today, without transfers or personal-loan money (as the other
  reports, KAL-DBT-004); equal amounts newest first. The answer names the window
  (`start`, `end`) and each row's transaction and account id. `days` is 1–366 and
  `limit` 1–100; the page offers 30/90/180/365 and 25/50/100, as before. The
  dashboard widget keeps calling `largest_transactions` unchanged (wave B).
- **The link to the ledger:** the ledger cannot open one transaction from its
  address, so a row's date links to `/transactions?account_id=…&date_from=D&date_to=D&type=expense`,
  where the expense is one of that day's rows (Open-question default, with this
  choice). The Type column went, as every row is an expense; the description is
  shown whole and wraps, where the old page cut it at 50 characters.
- **Budget variance** keys budgets and spending by category id; each row has
  `category_id` (null for spending without a category, shown as `—` as before),
  and the answer has `over_budget_count`. Two categories of one name (`Inne`
  under two parents) are two rows with a plan each; they read alike on the page,
  as the old page shows names without the parent. The month stays the calendar
  month; a line under the controls says so, and that unlike the Realization tab it
  counts uncategorised spending and never calls a category without a budget over.
- A month with no row shows the frame's empty state and no export (the old page
  showed zeros and an empty table), as the income statement does.
- **Frame change:** `ReportTable` scrolls sideways inside its card when it is
  wider, and a column may be `nowrap`. On a phone the largest-transactions table
  clipped its amounts before.
- New scenarios: KAL-RPT-301 (largest transactions), KAL-RPT-302 (budget variance).
### Lane R3 notes

- **Savings rate:** `GET /reports/savings-rate?months=` (1 to 60; the page offers
  6, 12 and 24) gives each month's income, expenses, savings and rate, with
  `meets_target` and `in_progress` (this month, not over yet), the target and
  the average. The 20% target is `SAVINGS_RATE_TARGET_PCT` in the service; the
  dashboard's constant points at it. The average keeps the old page's rule, a
  month without income counts as 0% (`average_savings_rate_pct`, not
  `mean_savings_rate_pct`); the API description and the page both say so, and
  the page says the last month is not over yet. The target line is drawn
  (Open-question default): its `markLine` sits inside the series. A month
  without income is a gap in the line, as before. Month names come from
  `common.month_short_*`: the table reads `Jul 2025` where it read `2025-07`;
  the CSV keeps `2025-07`. The table has a title now, "Month by Month", because
  `ReportTable` takes one.
- **Year over year:** the API adds `months_compared`, `this_year_to_date`,
  `last_year_same_months`, `delta_to_date`, `favourable` and `empty`. For the
  year in progress the figures compare its months so far, this month included,
  with the same months of last year, and the page says so and gives the whole
  of last year beside it (Open-question default: whole months were cheap;
  day by day would need another query). Less income reads as bad, less spent as
  good (Open-question default). Month names are the translation's short ones,
  in the chart and the CSV; a CSV `delta_pct` with no last year is empty, where
  it was `—`. The years on offer come from `/reports/period`, not this year and
  five back.
- **Year to date:** the API adds `start` and `end` (the days summed, both
  included), `empty`, and `share_pct` on each of the ten categories, a share of
  all the year's expenses (`CategoryShareResponse`); the ring's tooltip shows it.
  The page names the days, so a past year reads as the whole year. A missing
  savings rate is empty in the CSV, where it was 0. The ring keeps the old six
  colours; its names stand at the chart's edges, cut at 96px, so a phone shows
  them.
- **All three:** an empty month of these reports is `0.00`, not `0`. A report
  with nothing in its period shows the frame's empty state and no export,
  where the old pages showed zeros. `ReportTable` scrolls sideways on a phone
  instead of cutting off columns (one CSS line). The pie is registered in
  `charts.ts`.
- **New scenarios:** KAL-RPT-201 (savings rate), KAL-RPT-202 (year over year),
  KAL-RPT-203 (year to date), in `tests/e2e/test_reports_rates.py`, each in a
  period no other test books in. That the target line sits in the series is
  checked in `web/tests/reportRates.test.ts`, not in the browser.
### Lane R2 notes

- **Range end (R1's open choice): the endpoints got an inclusive parameter.**
  Money flow, spending by category and top merchants take `last`, the last day
  included, beside the old exclusive `end` (kept for API clients); money flow also
  takes `year` and `month`. `services/report_window.py` (`ReportWindow.of`) works the
  days out and refuses a request that names no one period
  (`errors.report.period_unclear`, at `start` or `end`). The page sends what the
  member picked (`web/src/screens/reports/periodQuery.ts`); no date sums in
  TypeScript. Rejected: the page passing the day after the last one.
- **Money flow is checked like the other ranges now**: reversed or over 366 days is
  422 at `end`; before, it took any range forward (stricter request, plan default).
- **Money flow labels** come in the member's language (`get_member_language`,
  `MoneyFlowLabels.in_language`), still unique per graph: the page names ECharts
  nodes by them, never by id (watch-out kept). A bearer token gets English.
- **Loans beside the net (plan default):** the answer has `loans` (as the income
  statement's), `outcome` (`surplus`/`deficit`) and `outcome_amount` (the net without
  its sign); the page shows "Lent or repaid"/"Borrowed…" figures beside the net.
  KAL-RPT-102.
- **Transfers figure** stands in the accounts view always (0.00 when none); the old
  page hid it at zero, which would have been a sum test in TypeScript.
- **Top merchants opens on the 1st of the month to today** (the frame's one range),
  not 30 days back as before; the page now says that expenses without a payee are
  not counted (watch-out). Its payee column read `common.payee` (a missing key) on
  the old page; it reads "Payee" (`transactions.payee_field`).
- **Spending by category** answers `last`, so the CSV is named after the last day
  picked, not the day after (watch-out). Shares are written to one place in the page
  (formatting only). The donut keeps ECharts' own palette, as the old page did: the
  theme has five series colours. On a phone its legend overlapped the ring, as on the
  old page; the coordinator moved it under the ring (see Coordinator notes).
- **Order of the controls:** the frame puts the period first, then money flow's view,
  depth and top-N; the old page had view and period kind first.
- **Charts:** `SankeyChart` and `PieChart` registered in `components/charts.ts`
  (R3 registers the pie too: keep one on merge).
- **New scenarios:** KAL-RPT-101 (spending by category over a range), KAL-RPT-102
  (money flow's loan money beside the net).

### Coordinator notes

- **Merges.** The four lanes were merged in the order R1, R4, R3, R2. Shared
  lists (`PORTED_PATHS`, `screens.ts`, the accessibility table, the inventory
  rows) took the union of both sides; the NiceGUI register list in
  `reports_canned/__init__.py` took the lines both sides kept, so only
  `net_worth_statement` is left there. `charts.ts` kept R2's single import of
  Bar, Line, Pie and Sankey. The import of `check_report_range` in
  `api/v1/reports.py` became unused once R2's `ReportWindow` took over the range
  checks of spending and top merchants, and was removed.
- **Order-dependent e2e test.** In the first full `verify.sh --e2e` run,
  `test_canned_report_dates.py` failed: its emptied range (15 to 40 days back)
  held another test's purchase, so "Nothing in this period" never showed. Its
  window now lies in 2009, where no other test seeds; the assertion is unchanged.
  The second full run passed (579 e2e).
- **Walk fixes.** The walk (light and dark, 1280 and 390 px, 11 report paths, no
  overflow, no console error) found the spending donut's legend over its ring on
  a phone: the legend is now one scrolling row under the ring. The year-over-year
  select labelled "Compare Year" picks expenses or income, so it reads "Compare".
- **Chore inbox.** CSV formula cells (shared with the ledger export), the
  dashboard's own largest-transactions query, and `/reports/period` offering 1970
  went to `docs/plans/chores.md`.
- **Owner trial.** On 2026-12-29 the owner tried the reports on the trial app
  and accepted them ("działają"). A stale session cookie from an earlier trial
  database still answers 500; that is the chore inbox entry of 2026-12-22.
- **Second order-dependent e2e test.** A later full run failed
  `test_reports_lists.py::test_budget_against_spending_for_a_month`: Total Planned
  read 1,900.00, because the annual review e2e books 600.00 of budgets in every month
  of the year five back, the year KAL-RPT-302's test used (and the year-to-date
  summary's). Its month is now seven years back; the assertions are unchanged.
- **Removed assertions.** `TestCashFlowStatement.test_mirrors_income_statement_totals`
  in `tests/unit/services/test_report_service.py` (its three asserts on inflows,
  outflows and net) went with `ReportService.cash_flow_statement`, which lane R1
  deleted when the owner merged the cash-flow statement into the income statement.
  The same totals are asserted on the income statement (KAL-RPT-013 to 015), and
  `/reports/cash-flow` is a 302 to it.
- **Third order-dependent e2e test.** The gate's acceptance run failed
  `test_reports_rates.py::test_the_savings_rate_of_each_month`: its month, 17 back,
  was July of last year, where `test_budget_comparisons.py` books 355.00, so expenses
  read 3,355.00. The month now skips a July. Year over year compared three and four
  years back, and four back is the year of `test_money_flow.py`, `test_reports.py` and
  `test_spending_by_category.py`; it now compares nine and ten back. Assertions are
  unchanged. The report e2e that assert a period's totals now book in periods no
  other e2e file books transactions in, with two exceptions that hold for another
  reason: the year-to-date summary's year (five back) is the annual review's, which
  books only budgets there, and KAL-RPT-301 books days before today, which other files
  use too, with amounts large enough to lead the list and rows found by name.
- **KAL-RPT-016.** The frame's refusal of a reversed or over-366-day range under
  the last day (an Open-question default) had tests but no page scenario; KAL-API-016
  names only the API's 422. KAL-RPT-016 now says it, covered by the money flow e2e
  (reversed range, no figure shown) and `test_api_report_flows.py` (both refusals at
  `end`, one day drawn).

## Implementation

Landed on 2026-12-29 (PR #587).

| SHA | Author | Date | Message |
|---|---|---|---|
| `5a120be5` | Dawid Adamski | 2026-12-29 | Merge pull request #587 from DawidAdamski/plan/spa-insight-wave-a |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/harness/runs/spa-insight-wave-a.jsonl
- docs/plans/chores.md
- docs/plans/spa-insight-wave-a.md
- src/kaleta/api/v1/reports.py
- src/kaleta/auth/session.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/schemas/analysis.py
- src/kaleta/schemas/auth.py
- src/kaleta/services/money_flow_service.py
- src/kaleta/services/report_service.py
- src/kaleta/services/report_window.py
- src/kaleta/spa.py
- src/kaleta/views/dashboard_widgets/constants.py
- src/kaleta/views/reports_canned/__init__.py
- src/kaleta/views/reports_canned/budget_variance.py
- src/kaleta/views/reports_canned/cash_flow.py
- src/kaleta/views/reports_canned/catalog.py
- src/kaleta/views/reports_canned/income_statement.py
- src/kaleta/views/reports_canned/landing.py
- src/kaleta/views/reports_canned/largest_transactions.py
- src/kaleta/views/reports_canned/money_flow.py
- src/kaleta/views/reports_canned/savings_rate.py
- src/kaleta/views/reports_canned/scaffold.py
- src/kaleta/views/reports_canned/spending_by_category.py
- src/kaleta/views/reports_canned/top_merchants.py
- src/kaleta/views/reports_canned/yoy.py
- src/kaleta/views/reports_canned/ytd_summary.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_canned_report_dates.py
- tests/e2e/test_debt_tracking.py
- tests/e2e/test_money_flow.py
- tests/e2e/test_navigation.py
- tests/e2e/test_reports.py
- tests/e2e/test_reports_lists.py
- tests/e2e/test_reports_rates.py
- tests/e2e/test_spa_shell.py
- tests/e2e/test_spending_by_category.py
- tests/integration/test_api_income_statement.py
- tests/integration/test_api_report_flows.py
- tests/integration/test_api_report_lists.py
- tests/integration/test_api_report_rates.py
- tests/integration/test_session_writes.py
- tests/unit/services/test_money_flow_service.py
- tests/unit/services/test_report_service.py
- web/src/components/charts.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/screens.ts
- web/src/screens/reports/BudgetVarianceScreen.vue
- web/src/screens/reports/IncomeStatementScreen.vue
- web/src/screens/reports/LargestTransactionsScreen.vue
- web/src/screens/reports/MoneyFlowScreen.vue
- web/src/screens/reports/PeriodControls.vue
- web/src/screens/reports/ReportChart.vue
- web/src/screens/reports/ReportFigure.vue
- web/src/screens/reports/ReportFrame.vue
- web/src/screens/reports/ReportRow.vue
- web/src/screens/reports/ReportTable.vue
- web/src/screens/reports/ReportsScreen.vue
- web/src/screens/reports/SavingsRateScreen.vue
- web/src/screens/reports/SpendingByCategoryScreen.vue
- web/src/screens/reports/TopMerchantsScreen.vue
- web/src/screens/reports/YearOverYearScreen.vue
- web/src/screens/reports/YtdSummaryScreen.vue
- web/src/screens/reports/catalog.ts
- web/src/screens/reports/csv.ts
- web/src/screens/reports/parts.ts
- web/src/screens/reports/period.ts
- web/src/screens/reports/periodQuery.ts
- web/src/screens/reports/rates.ts
- web/src/screens/reports/reportChart.ts
- web/tests/reportFlows.test.ts
- web/tests/reportLists.test.ts
- web/tests/reportRates.test.ts
- web/tests/reports.test.ts
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
