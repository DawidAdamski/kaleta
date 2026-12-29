---
plan_id: spa-insight-wave-a
title: Port the insight screens, wave A (the reports)
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the insight screens, wave A

Parent: [spa-screens-insight](spa-screens-insight.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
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
  on offer: every year with a transaction, and this year. That replaces the
  current year and five back of four views. A range has both days included; the
  endpoint refuses a reversed or over-366-day one through `check_report_range`,
  with `field: "end"`, and the frame shows it under the field, keeping the report
  away instead of drawing an empty one (Open-question default). The two range
  endpoints already answer that way. They still take an exclusive `end`, so a
  page over them passes the day after the last one, or gets a new parameter:
  lane R2's choice, not done here.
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
  theme has five series colours. On a phone its legend still overlaps the ring, as on
  the old page.
- **Order of the controls:** the frame puts the period first, then money flow's view,
  depth and top-N; the old page had view and period kind first.
- **Charts:** `SankeyChart` and `PieChart` registered in `components/charts.ts`
  (R3 registers the pie too: keep one on merge).
- **New scenarios:** KAL-RPT-101 (spending by category over a range), KAL-RPT-102
  (money flow's loan money beside the net).
