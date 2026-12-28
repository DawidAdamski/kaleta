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
