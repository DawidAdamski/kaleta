# Screens: insight

Details behind the [screen inventory](../screen-inventory.md). Read from the code at
`c075dfbb` on 2026-12-21 by one agent per screen, then checked by another.

## `/` {#page-dashboard}

Home page: a customizable 4-column grid of 15 selectable widgets (13 on by default) that the user can drag, resize, enable and reset. Below 768 px it renders stacked bands (Now, Month, Watch, Latest) led by the safe-to-spend hero instead. Artboards 1c (desktop) and 1f (phone).

**Verdict:** port, size XL. It is the home page, pinned in the sidebar, with its own artboards and scenarios, and it duplicates no other page. The seven legacy KPI widgets can be left out: resolve_user_layout always replaces them through migrate_legacy_kpis and Customize hides them, so the page can no longer render them.

**View files**

- `src/kaleta/views/dashboard.py`
- `src/kaleta/views/dashboard_widgets/__init__.py`
- `src/kaleta/views/dashboard_widgets/registry.py`
- `src/kaleta/views/dashboard_widgets/layout.py`
- `src/kaleta/views/dashboard_widgets/helpers.py`
- `src/kaleta/views/dashboard_widgets/constants.py`
- `src/kaleta/views/dashboard_widgets/balance_card.py`
- `src/kaleta/views/dashboard_widgets/month_card.py`
- `src/kaleta/views/dashboard_widgets/wizard_actions.py`
- `src/kaleta/views/dashboard_widgets/cashflow_chart.py`
- `src/kaleta/views/dashboard_widgets/budget_variance_month.py`
- `src/kaleta/views/dashboard_widgets/top_merchants.py`
- `src/kaleta/views/dashboard_widgets/ytd_summary.py`
- `src/kaleta/views/dashboard_widgets/upcoming_planned.py`
- `src/kaleta/views/dashboard_widgets/largest_transactions.py`
- `src/kaleta/views/dashboard_widgets/savings_rate_trend.py`
- `src/kaleta/views/dashboard_widgets/quick_actions.py`
- `src/kaleta/views/dashboard_widgets/recent_transactions.py`
- `src/kaleta/views/dashboard_widgets/net_worth_trend.py`
- `src/kaleta/views/dashboard_widgets/safe_to_spend.py`
- `src/kaleta/views/dashboard_widgets/credit_utilization.py`
- `src/kaleta/views/dashboard_widgets/total_balance.py`
- `src/kaleta/views/dashboard_widgets/month_income.py`
- `src/kaleta/views/dashboard_widgets/month_expenses.py`
- `src/kaleta/views/dashboard_widgets/month_net.py`
- `src/kaleta/views/dashboard_widgets/net_worth.py`
- `src/kaleta/views/dashboard_widgets/predicted_30d.py`
- `src/kaleta/views/dashboard_widgets/savings_rate_kpi.py`
- `src/kaleta/views/components/amount_label.py`
- `src/kaleta/views/chart_utils.py`
- `src/kaleta/views/theme.py`

**Service calls**

- read: `ReportService.total_balance`, `ReportService.balance_delta_vs_days_ago`, `AccountService.balance_breakdown`, `ReportService.current_month_point`, `NetWorthService.get_summary`, `ForecastService.forecast_account`, `ReportService.savings_rate`, `ReportService.mean_savings_rate_pct`, `ReserveFundService.emergency_cover_months`, `WizardActionService.get_action_items`, `ReportService.cashflow_last_n_months`, `ReportService.budget_variance`, `ReportService.top_merchants`, `ReportService.ytd_summary`, `ReportService.largest_transactions`, `ReportService.recent_transactions`, `ReportService.safe_to_spend`, `CreditService.list_cards`, `PlannedTransactionService.get_occurrences`, `TransactionService.signed_amount`, `TransactionService.format_signed_amount`, `ReportService.current_month_summary`, `ReportService.month_net_delta`, `ReportService.savings_rate_delta`
- write: `PlannedTransactionService.post_occurrence`

**API gaps**

- `ReportService.total_balance / ReportService.balance_delta_vs_days_ago`: No endpoint returns the total balance or its change against 30 days ago (absolute, percent, reference date). GET /accounts/ gives today's balances only, so the total can be summed but the delta cannot be read.
- `AccountService.balance_breakdown`: No endpoint for the three largest accounts by absolute balance plus the count and sum of the rest. GET /accounts/ returns every account, so the client would repeat the ranking and the sum.
- `ReportService.current_month_point / ReportService.savings_rate / ReportService.mean_savings_rate_pct`: No savings-rate endpoint. GET /reports/cashflow has income, expenses and net per month from the same query, but no rate_pct, no target check and no mean that skips months without income.
- `NetWorthService.get_summary`: GET /net-worth/ returns the current snapshot only. The net worth trend widget needs the 12-month history: there is no history field and no history_months parameter.
- `ForecastService.forecast_account`: Not blocking. GET /forecast/balance does not return predicted_balance_30d, but the client can read it from points: it is the first forecast point dated today + 30 days or later, and a dash when there is none. A ready field would save the SPA from repeating that rule. kpis.predicted is a different figure, the last forecast point.
- `ReserveFundService.emergency_cover_months`: No aggregate cover figure. GET /reserve-funds/ and GET /reserve-funds/{id} are the only reads, and months_of_coverage is on the single-fund response, so the client would need one call per emergency fund and its own sum.
- `WizardActionService.get_action_items`: No endpoint. The ActionItem schema exists in schemas/wizard_actions.py but no router serves it.
- `wizard_mentor_dismissed (read by the wizard_actions widget)`: Mentor dismissals live only in app.storage.user, so neither the service nor the API can filter them. A server-side preference, or a dismissed flag on the item, is needed.
- `dashboard_layout (POST /_dashboard/layout and the Customize dialog)`: The layout is saved through a NiceGUI-only route into app.storage.user. No /api/v1 endpoint reads, writes or resets a layout, and no table stores it.
- `ReportService.recent_transactions`: GET /transactions/ has no is_internal_transfer filter, while the widget leaves paired transfers out. TransactionResponse also has category_id and account_id but no names, so two more lists are needed.
- `ReportService.largest_transactions`: No endpoint. GET /transactions/ has no sort by amount and no filter for internal transfers, so a top five cannot be asked for.
- `ReportService.budget_variance`: GET /reports/budget-variance exists and returns spent_pct and over_budget, but no overspend amount, no severity and no over-budget filter or limit. The client must filter, cut to five and classify.
- `PlannedTransactionService.get_occurrences`: Occurrences exist only per plan (GET /planned-transactions/{id}/occurrences). There is no list across all plans, no exclude_posted option, and the response has no planned_id or name.
- `PlannedTransactionService.post_occurrence`: No endpoint posts one occurrence as a transaction. The router has skip and unskip only.
- `CreditService.list_cards`: There is no credit router at all. The CardView schema with utilization_pct exists but is not served.
- `All writes from the browser`: api/deps.py accepts a session cookie for safe methods only, so posting an occurrence or saving a layout from the SPA depends on the spa-session-writes plan.

**Rules to move out of the view**

- Layout validation: drop unknown and duplicate widget ids, replace a size that is not allowed with the default size, and keep the stored layout when nothing valid is left. (`src/kaleta/views/dashboard.py:240` → new dashboard layout service with a layout schema)
- Layout resolution on read: clean the stored list, fall back to the old id-only list, then to the defaults. It repeats the validation at dashboard.py:240. (`src/kaleta/views/dashboard_widgets/layout.py:79` → new dashboard layout service)
- The seven old KPI widgets become balance_card or month_card, at the position of the first one replaced, without adding a card twice. (`src/kaleta/views/dashboard_widgets/layout.py:36` → new dashboard layout service, or a one-time migration when layouts move to the database)
- Reset layout keeps the enabled widgets, puts them in canonical order at default sizes, and places opt-in extras after them; Reset widgets restores every default. (`src/kaleta/views/dashboard.py:278` → new dashboard layout service)
- A saved layout must keep at least one widget; newly enabled widgets are added at the end with their default size. (`src/kaleta/views/dashboard.py:661` → new dashboard layout service and layout schema)
- The widget catalogue itself: ids, default and allowed sizes, legacy flag and default order. The server needs it to validate a layout and the SPA needs it to draw one. (`src/kaleta/views/dashboard_widgets/registry.py:213` → widget catalogue schema served with the layout)
- The phone always leads with safe_to_spend, even when the stored layout does not have it, and legacy widgets are left out of the bands. (`src/kaleta/views/dashboard_widgets/registry.py:191` → new dashboard layout service)
- The six-month average savings rate asks for seven months and drops the current, unfinished one; months without income are skipped, and no rated month means no figure. (`src/kaleta/views/dashboard.py:400` → ReportService (a six-month average method) and a savings-rate response schema)
- The savings-rate target is a constant 20 percent, because no setting exists. The pace bar colour and tick depend on it. (`src/kaleta/views/dashboard_widgets/constants.py:11` → ReportService, returned as a target field)
- A budget row is severe from 110 percent of plan; the widget shows only over-budget rows, at most five. (`src/kaleta/views/dashboard_widgets/budget_variance_month.py:48` → ReportService.budget_variance and BudgetVarianceRowResponse (severity, overspend))
- Credit utilization bands: under 30 percent good, from 30 percent warning, from 70 percent bad. (`src/kaleta/views/dashboard_widgets/credit_utilization.py:39` → CreditService and the CardView schema)
- An occurrence can be posted from the widget only when its date is today or earlier; the widget looks 14 days ahead, leaves posted ones out and shows six. (`src/kaleta/views/dashboard_widgets/upcoming_planned.py:58` → PlannedTransactionService and PlannedOccurrenceResponse (a can_post field))
- An upcoming occurrence that is not income is shown as an expense, so a planned transfer reads as money out. (`src/kaleta/views/dashboard_widgets/upcoming_planned.py:48` → PlannedTransactionService, with a signed amount or direction on PlannedOccurrenceResponse)
- Mentor hints the user dismissed on the wizard page are removed from the action items; all other items stay. (`src/kaleta/views/dashboard_widgets/wizard_actions.py:43` → WizardActionService, once dismissals are stored on the server)
- The safe-to-spend bar shares are clamped at zero and normalised to 100 percent, and an overspent month shows zero free money in the legend. (`src/kaleta/views/dashboard_widgets/safe_to_spend.py:54` → SafeToSpend in report_service.py and SafeToSpendResponse)
- The sign of a transfer leg follows transfer_direction and a zero has no sign or colour; the view calls TransactionService for it, so the client would repeat it. (`src/kaleta/views/dashboard_widgets/recent_transactions.py:155` → TransactionResponse (a signed_amount field))
- The top-merchants widget covers 30 days back up to, but not including, today, because it passes today as the service's exclusive end. /reports/top-merchants includes today. (`src/kaleta/views/dashboard_widgets/top_merchants.py:29` → one shared window definition in ReportService, or the endpoint defaults)

**Live behaviour**

- No timers and no background tasks. The page waits up to 10 s for the websocket and asks the browser for its width before it builds the grid or the bands; widgets then render one after another in one session, so a cold Prophet fit in the 30-day forecast (run in a thread pool, cached per process) holds up everything after it. Drag, resize and Alt+Arrow moves are plain JavaScript with SortableJS that posts the whole layout to /_dashboard/layout.

**Browser state**

- dashboard_layout: read and written; ordered list of {id, cols, rows}
- dashboard_widgets: read as the old id-only layout; removed by both resets
- wizard_mentor_dismissed: read only, to hide dismissed mentor hints; written by the wizard page and the settings features tab
- dark_mode: read only, for chart colours

**Watch out for**

- Most of the data has no endpoint: action items, savings rate, net worth history, largest transactions, occurrences across plans, credit cards and the layout all need API work first, so this is one of the most expensive screens.
- Stored layouts live in NiceGUI's app.storage.user. Without a migration, every user loses a customised dashboard when NiceGUI is removed.
- ReportService.current_month_summary, month_net_delta and savings_rate_delta are called only by the unreachable legacy widgets within this page; check other callers before keeping or exposing them.
- From reading the code, not run: Customize works on the layout read at page load, so saving it after a drag or resize in the same visit would write the old order and sizes back. Decide whether to keep or fix this.
- From reading the code, not run: the forecast covers 30 days after the last transaction, so the 30-day balance is a dash whenever the last transaction is older than today. Using kpis.predicted instead would change what the user sees.
- ReportService.total_balance adds account balances without currency conversion and the view always writes zł, while net worth converts. The port should not hide that difference.
- The upcoming-planned widget and its Post button have no KAL scenario, and a search of tests/ for upcoming_planned and post_planned found no test of them, so characterisation tests are needed first.
- Desktop or phone is chosen once on the server at page load; an SPA will react to resizing, and KAL-DSH-007 and KAL-DSH-008 also expect different markup at each width.
- Independent widget requests fix the slow first load that dashboard-first-load-speed describes, but the forecast and net worth are each used in two places (month card and Watch band) and should share one request.

**Scenarios:** KAL-DSH-001, KAL-DSH-002, KAL-DSH-003, KAL-DSH-004, KAL-DSH-005, KAL-DSH-006, KAL-DSH-007, KAL-DSH-008, KAL-DSH-009, KAL-DSH-010, KAL-DSH-011, KAL-DSH-012, KAL-WAC-001, KAL-WAC-002, KAL-WAC-003, KAL-WAC-004, KAL-WAC-005, KAL-FND-003, KAL-TRF-003, KAL-UIX-002

**End-to-end tests:** `tests/e2e/test_dashboard_customize.py`, `tests/e2e/test_dashboard_desktop.py`, `tests/e2e/test_dashboard_mobile.py`, `tests/e2e/test_dashboard_account_overflow.py`, `tests/e2e/test_dashboard_transfer_sign.py`, `tests/e2e/test_wizard_actions_widget.py`, `tests/e2e/test_reserve_funds.py`, `tests/e2e/test_accessibility.py`

## `/reports` {#page-reports}

Landing page of the report library: one keyboard-reachable card link per ready-made report (11, from a static catalog) and a button to /reports/builder.

**Verdict:** port, size S. It is the sidebar entry for Insight and the only index of the ready-made reports; a dashboard quick action also links to it.

**View files**

- `src/kaleta/views/reports_canned/landing.py`
- `src/kaleta/views/reports_canned/catalog.py`

**Service calls**

- None.

**API gaps**

- None.

**Rules to move out of the view**

- None.

**Live behaviour**

- none

**Browser state**

- None in the page itself; the shared page_layout shell reads and writes its own keys.

**Watch out for**

- The catalog (slug, i18n keys, icon, colour) must stay in step with every merge or drop decided for the individual reports.
- tests/e2e/test_accessibility.py keeps a known color-contrast violation for this page and also expects listed problems to still be there, so a port that fixes it must update that list.

**Scenarios:** KAL-NAV-004, KAL-UIX-009, KAL-UIX-002

**End-to-end tests:** `tests/e2e/test_navigation.py`, `tests/e2e/test_pointer_only_controls.py`, `tests/e2e/test_accessibility.py`

## `/reports/budget-variance` {#page-reports-budget-variance}

Planned against actual spending per expense category for one calendar month, with three KPIs, a bar chart, a table and CSV export.

**Verdict:** merge, size S. Candidate to merge into /budgets: its Realization tab (BudgetService.realization_for_month, GET /api/v1/budgets/realization) already shows planned, actual, remaining and percent per expense category with a budget or spending, plus totals and an over count. Only this page has the CSV export, the plan/actual chart and the uncategorised row, so the owner must decide whether those move.

**View files**

- `src/kaleta/views/reports_canned/budget_variance.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `ReportService.budget_variance`

**API gaps**

- `ReportService.budget_variance`: GET /api/v1/reports/budget-variance covers every row and total. Only the over-budget count KPI (over_budget_rows) is missing as a field; it can be counted from the rows' over_budget flags.

**Rules to move out of the view**

- The year can be chosen only from the current year and the five before it, regardless of the data. (`src/kaleta/views/reports_canned/scaffold.py:28` → The shared report frame, or a ReportService method that returns the years with data)

**Live behaviour**

- No polling. A one-shot 0.01 s ui.timer reloads the data after a year or month change.

**Browser state**

- dark_mode (read): picks the chart colours.

**Watch out for**

- The two screens can disagree: this report includes uncategorised spending (shown as a dash) and marks unbudgeted spending as not over budget, while realization leaves uncategorised out and its API describes unbudgeted spending as over.
- The default month differs: this page uses the calendar month, /budgets uses budget_period_for with the user's budget month start day.
- ReportService.budget_variance keys budgets by category name (report_service.py:767), so two budgeted categories with the same name keep only one plan while their spending is added together.
- No page scenario or e2e test covers it.

**Scenarios:** KAL-API-016 (API endpoint only)

**End-to-end tests:** none

## `/reports/cash-flow` {#page-reports-cash-flow}

Inflows and outflows per category for one calendar month, with three KPIs, a diverging bar chart and CSV export.

**Verdict:** merge, size S. Candidate to merge into /reports/income-statement: cash_flow_statement (report_service.py:738-751) calls income_statement and only renames income to inflows and expenses to outflows. The page shows the same figures with a different chart, and drops the loan lines the income statement has.

**View files**

- `src/kaleta/views/reports_canned/cash_flow.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `ReportService.cash_flow_statement`

**API gaps**

- `ReportService.cash_flow_statement`: No route exposes it. GET /api/v1/reports/cashflow is a different report (monthly totals for the last N months), but GET /api/v1/reports/income-statement returns the same categories, totals and net under other names.

**Rules to move out of the view**

- The year can be chosen only from the current year and the five before it, regardless of the data. (`src/kaleta/views/reports_canned/scaffold.py:28` → The shared report frame, or a ReportService method that returns the years with data)

**Live behaviour**

- No polling. A one-shot 0.01 s ui.timer reloads the data after a year or month change.

**Browser state**

- dark_mode (read): picks the chart colours.

**Watch out for**

- The report leaves out personal-loan money although that is real cash in and out, so 'Net cash flow' equals net income; keeping the page would need a decision on what it should measure.
- The names cash-flow (page) and cashflow (existing endpoint) mean different data and are easy to wire up wrongly.
- No KAL scenario or e2e test covers the page.

**Scenarios:** none

**End-to-end tests:** none

## `/reports/income-statement` {#page-reports-income-statement}

Monthly profit and loss by category: three KPIs, a bar chart, income and expense tables, a separate Loans table and CSV export.

**Verdict:** port, size S. It is the fullest monthly report, the only one of the pair that shows loan money, and the natural target if cash-flow is merged.

**View files**

- `src/kaleta/views/reports_canned/income_statement.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `ReportService.income_statement`

**API gaps**

- `ReportService.income_statement`: GET /api/v1/reports/income-statement drops loans_in and loans_out: neither IncomeStatementResponse nor the route carries them, so the SPA cannot draw the Loans table required by KAL-DBT-004.

**Rules to move out of the view**

- The year can be chosen only from the current year and the five before it, regardless of the data. (`src/kaleta/views/reports_canned/scaffold.py:28` → The shared report frame, or a ReportService method that returns the years with data)

**Live behaviour**

- No polling. A one-shot 0.01 s ui.timer reloads the data after a year or month change.

**Browser state**

- dark_mode (read): picks the chart colours.

**Watch out for**

- Without the loan fields in the API, a port would silently lose the behaviour of KAL-DBT-004.
- Amounts are labelled 'zł' by a hard-coded formatter (formatters.py:28), and ReportService has no currency handling, so other currencies are summed as they are.

**Scenarios:** KAL-DBT-004, KAL-UIX-009

**End-to-end tests:** `tests/e2e/test_debt_tracking.py`, `tests/e2e/test_pointer_only_controls.py`

## `/reports/largest-transactions` {#page-reports-largest-transactions}

The 25, 50 or 100 largest transactions of the last 30, 90, 180 or 365 days in a table, with CSV export.

**Verdict:** port, size S. No other page ranks transactions by amount with a window and a limit; the dashboard widget largest_transactions uses the same service method but is only a widget.

**View files**

- `src/kaleta/views/reports_canned/largest_transactions.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/components/amount_label.py`
- `src/kaleta/views/components/empty_state.py`

**Service calls**

- read: `ReportService.largest_transactions`

**API gaps**

- `ReportService.largest_transactions`: No route or response schema exists. GET /api/v1/transactions/ cannot replace it: it has no sort by amount and always orders by date.

**Rules to move out of the view**

- None.

**Live behaviour**

- No polling. A one-shot 0.01 s ui.timer reloads the data after a days or limit change.

**Browser state**

- None.

**Watch out for**

- The description promises 'Biggest expenses', but the page passes no tx_type, so income and loan-linked rows appear as well; decide the intended behaviour before fixing the API contract.
- The window has only a lower bound (date >= today minus days), so future-dated transactions are included.
- The rows carry no transaction id, so the SPA could not link a row to the ledger unless the new schema adds one.
- No KAL scenario or e2e test covers the page.

**Scenarios:** none

**End-to-end tests:** none

## `/reports/money-flow` {#page-reports-money-flow}

Sankey diagram from income through the budget (or through accounts) to expenses for a month, a year or a custom range, with category depth, a top-N limit, KPIs and CSV export.

**Verdict:** port, size M. It is the only Sankey view, has its own BDD feature (KAL-FLW) and its endpoint already exists.

**View files**

- `src/kaleta/views/reports_canned/money_flow.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`
- `src/kaleta/views/components/empty_state.py`

**Service calls**

- read: `MoneyFlowService.build`

**API gaps**

- `MoneyFlowService.build`: GET /api/v1/reports/money-flow covers range, top_n, depth and mode but passes no labels, so structural nodes (Budget, Surplus, Covered from savings, Other, Uncategorised, Loans) and the suffixes that separate equal names come back in English only. It needs a language, or stable label keys plus a separate suffix.

**Rules to move out of the view**

- The view picks the date range for the chosen period: whole month, whole year, or a custom range with an inclusive end date. The date arithmetic is already in the service module (month_bounds, year_bounds and inclusive_end_exclusive), but the endpoint takes only start and an exclusive end, so the SPA would have to repeat it. (`src/kaleta/views/reports_canned/money_flow.py:79` → GET /reports/money-flow parameters (year and month, or an inclusive end))
- An empty, incomplete or invalid date keeps the last valid range and does not reload the report. (`src/kaleta/views/reports_canned/scaffold.py:81` → Shared SPA date-range control; the API already types both dates)
- The year can be chosen only from the current year and the five before it, regardless of the data. (`src/kaleta/views/reports_canned/scaffold.py:28` for the month period and `src/kaleta/views/reports_canned/money_flow.py:177` for the year period → The shared report frame, or a ReportService method that returns the years with data)

**Live behaviour**

- No polling. A one-shot 0.01 s ui.timer reloads the graph after each control change.

**Browser state**

- dark_mode (read): picks the node, ribbon and text colours.

**Watch out for**

- ECharts uses the node name as identity, so labels must stay unique; translating them in the SPA by node id would bypass the service's _disambiguate_labels.
- A custom range that ends before it starts shows an empty report today, while the API answers 422, so the SPA needs an inline message.
- The net KPI excludes loan money but the Surplus or Covered-from-savings node includes it, so they can differ; MoneyFlowResponse does not return loans_in and loans_out to explain it.
- The e2e test covers only the month view with a surplus; accounts view, depth, top-N, year and custom periods are tested below the UI or not at all.

**Scenarios:** KAL-FLW-001, KAL-FLW-002, KAL-FLW-003, KAL-FLW-004, KAL-FLW-005

**End-to-end tests:** `tests/e2e/test_money_flow.py`

## `/reports/net-worth-statement` {#page-reports-net-worth-statement}

Read-only snapshot: total assets, liabilities and net worth, one flat table of accounts with kind and balance in the default currency, a CSV export and a link to /net-worth.

**Verdict:** merge, size S. /net-worth makes the same get_summary call (history_months=13, same currency) and already shows both side totals and all accounts split by side, plus investments, physical assets and history; the statement even links there. Only the flat one-table layout and the CSV export are unique, so add an export to /net-worth. Owner decides.

**View files**

- `src/kaleta/views/reports_canned/net_worth_statement.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`

**Service calls**

- read: `NetWorthService.get_summary`

**API gaps**

- `NetWorthService.get_summary`: GET /api/v1/net-worth/ returns totals only. NetWorthSnapshotResponse has no per-account rows (name, is_asset, balance_in_default, rate_known), which the table and the CSV need, and it also lacks physical assets, holdings and history.
- `app.storage.user['currency']`: The user's default currency lives in NiceGUI storage. The endpoint takes default_currency as a query parameter (default PLN), but no endpoint was found that supplies the user's setting.

**Rules to move out of the view**

- The default currency for conversion comes from the user's stored setting and falls back to PLN. (`src/kaleta/views/reports_canned/net_worth_statement.py:22` → A user-preferences service and schema, used as the default by GET /net-worth)

**Live behaviour**

- none; the summary is loaded once before the page renders

**Browser state**

- app.storage.user['currency']: read, target currency for conversion, default PLN

**Watch out for**

- Totals include physical assets and holdings (net_worth_service.py:152) but the table and CSV list accounts only, so rows do not add up to Total assets although the description promises all assets and liabilities.
- formatters.fmt always prints 'zł' (formatters.py:28), so a user with another default currency sees converted amounts with the wrong symbol.
- Liability rows show the raw, normally negative balance while the liabilities total is positive; has_unknown_rates (1:1 fallback) is never shown.
- No KAL scenario or e2e test covers the page.

**Scenarios:** none

**End-to-end tests:** none

## `/reports/savings-rate` {#page-reports-savings-rate}

Monthly savings rate for the last 6, 12 or 24 months: latest and average rate, a line chart, a table of income, expenses, savings and rate, and a CSV export.

**Verdict:** port, size S. Reachable from the /reports catalog; the dashboard shows only a headline rate, not this history, table and export.

**View files**

- `src/kaleta/views/reports_canned/savings_rate.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `ReportService.savings_rate`, `ReportService.average_savings_rate_pct`

**API gaps**

- `ReportService.savings_rate`: There is no savings-rate endpoint. GET /reports/cashflow?months=N returns the same underlying months (income, expenses, net, label; N up to 60) but no rate_pct.
- `ReportService.average_savings_rate_pct`: No endpoint returns the multi-month average, whose rule is that a month without income counts as 0%.

**Rules to move out of the view**

- The latest rate is good (green) at 20% or more, otherwise orange. The 20 is hard-coded here and repeated for the chart's target line, although dashboard_widgets/constants.py:11 defines SAVINGS_RATE_TARGET_PCT and SavingsRatePoint.meets_target exists. (`src/kaleta/views/reports_canned/savings_rate.py:62` → ReportService (one target constant) with target_pct and meets_target in a savings-rate response schema)
- The 20% target used for the chart's mark line. (`src/kaleta/views/reports_canned/savings_rate.py:114` → Same savings-rate response schema (target_pct))

**Live behaviour**

- none beyond a one-shot 0.01 s ui.timer that reloads the data after the period changes

**Browser state**

- app.storage.user['dark_mode']: read, chart colours

**Watch out for**

- markLine is set at the top level of the ECharts options, not inside the series (savings_rate.py:108), so the 20% line probably does not draw today. Not checked in a browser.
- Two averages exist: this page counts months without income as 0%, while mean_savings_rate_pct skips them. The port must keep the choice explicit.
- The latest point is the current, unfinished month.
- No KAL scenario or e2e test covers the page.

**Scenarios:** none

**End-to-end tests:** none

## `/reports/spending-by-category` {#page-reports-spending-by-category}

Expense categories ranked by amount for a chosen date range (month to date by default), as a donut chart and a table with shares, with a CSV export.

**Verdict:** port, size S. Reachable from the /reports catalog, named by the flow in KAL-SPL-003, and its endpoint already exists.

**View files**

- `src/kaleta/views/reports_canned/spending_by_category.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`
- `src/kaleta/views/components/empty_state.py`

**Service calls**

- read: `ReportService.spending_by_category`

**API gaps**

- `ReportService.spending_by_category`: GET /reports/spending-by-category returns every field the page needs, but refuses ranges over 366 days and any end not after start with 422; the page accepts any range today.

**Rules to move out of the view**

- The user's end date is inclusive, so the view adds one day before calling the service, whose end is exclusive. (`src/kaleta/views/reports_canned/spending_by_category.py:48` → API query contract in api/v1/reports.py (an inclusive end, or one shared documented client helper))
- The default range is the first day of the current month to today. (`src/kaleta/views/reports_canned/spending_by_category.py:33` → Default start and end in the reports endpoint)
- An empty or incomplete date keeps the last valid range and does not reload. (`src/kaleta/views/reports_canned/scaffold.py:109` → The shared report frame in the SPA (client input rule; the API already rejects invalid dates))

**Live behaviour**

- none beyond a one-shot 0.01 s ui.timer that reloads the data after a date changes

**Browser state**

- app.storage.user['dark_mode']: read, chart colours

**Watch out for**

- The CSV file name uses the service's exclusive end, so it shows the day after the chosen end date (spending_by_category.py:119).
- Ranges over 366 days, and reversed ranges that now give an empty report, become 422 errors after the port.
- No e2e test opens this page; test_canned_report_dates.py covers only the shared date controls, through top-merchants.

**Scenarios:** KAL-SPL-003 (its covering tests are unit and integration, none opens the page), KAL-API-016 (API endpoint only)

**End-to-end tests:** none

## `/reports/top-merchants` {#page-reports-top-merchants}

The 20 payees with the highest spend in a chosen date range (last 30 days by default), as a bar chart and a table with transaction counts, with a CSV export.

**Verdict:** port, size S. Reachable from the /reports catalog, covered by KAL-PID-003 and two e2e files, and its endpoint already exists.

**View files**

- `src/kaleta/views/reports_canned/top_merchants.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`
- `src/kaleta/views/components/empty_state.py`

**Service calls**

- read: `ReportService.top_merchants`

**API gaps**

- `ReportService.top_merchants`: GET /reports/top-merchants returns name, amount and count and defaults to limit 20, but refuses ranges over 366 days and any end not after start with 422; the page accepts any range today.

**Rules to move out of the view**

- The user's end date is inclusive, so the view adds one day before calling the service, whose end is exclusive. (`src/kaleta/views/reports_canned/top_merchants.py:45` → API query contract in api/v1/reports.py (an inclusive end, or one shared documented client helper))
- The default range is 30 days back to today, unlike the month-to-date default of spending by category. (`src/kaleta/views/reports_canned/top_merchants.py:33` → Default start and end in the reports endpoint)
- An empty or incomplete date keeps the last valid range and does not reload. (`src/kaleta/views/reports_canned/scaffold.py:109` → The shared report frame in the SPA (client input rule; the API already rejects invalid dates))

**Live behaviour**

- none beyond a one-shot 0.01 s ui.timer that reloads the data after a date changes

**Browser state**

- app.storage.user['dark_mode']: read, chart colours

**Watch out for**

- Ranges over 366 days, and reversed ranges that now give an empty report, become 422 errors after the port.
- Both e2e files use the Quasar .q-table selector and the exact labels 'Date from' and 'Date to'.
- Expenses without a payee are left out and the page does not say so.

**Scenarios:** KAL-PID-003, KAL-API-016 (API endpoint only)

**End-to-end tests:** `tests/e2e/test_payee_identities.py`, `tests/e2e/test_canned_report_dates.py`

## `/reports/yoy` {#page-reports-yoy}

Compares each month of a chosen year with the previous year, on an expense or income basis: totals, the difference, a paired bar chart and a CSV export.

**Verdict:** port, size S. Reachable from the /reports catalog, and GET /reports/yoy already returns every field the page uses.

**View files**

- `src/kaleta/views/reports_canned/yoy.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `ReportService.yoy_comparison`

**API gaps**

- None.

**Rules to move out of the view**

- A rise is bad (red) only on the expense basis and everything else is green, so an income drop also shows green. (`src/kaleta/views/reports_canned/yoy.py:82` → YoYComparison and YoYComparisonResponse (a favourable flag), after deciding the income case)
- The year can be chosen from the current year and the five before it, regardless of the data. (`src/kaleta/views/reports_canned/yoy.py:46` → The shared report frame, or a ReportService method that returns the years with data)

**Live behaviour**

- none beyond a one-shot 0.01 s ui.timer that reloads the data after a selection changes

**Browser state**

- app.storage.user['dark_mode']: read, chart colours

**Watch out for**

- For the current year the total compares a year still in progress with the full previous year, so the difference misleads until December.
- An income drop is coloured green; port it as a deliberate fix or keep it knowingly.
- The monthly difference and percentage appear only in the CSV, and month names come from strftime, not from i18n.
- No page scenario or e2e test covers it.

**Scenarios:** KAL-API-016 (API endpoint only)

**End-to-end tests:** none

## `/reports/ytd-summary` {#page-reports-ytd-summary}

Income, expenses, net and savings rate for a chosen year (up to today for the current year), a chart of the ten largest expense categories and a CSV export.

**Verdict:** port, size S. Reachable from the /reports catalog, and GET /reports/ytd already returns every field the page uses.

**View files**

- `src/kaleta/views/reports_canned/ytd_summary.py`
- `src/kaleta/views/reports_canned/scaffold.py`
- `src/kaleta/views/reports_canned/formatters.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `ReportService.ytd_summary`

**API gaps**

- None.

**Rules to move out of the view**

- The CSV writes a missing savings rate (no income) as 0, while the page shows a dash. (`src/kaleta/views/reports_canned/ytd_summary.py:101` → YTDSummaryResponse already returns null; an export should keep it empty)
- The year can be chosen from the current year and the five before it, regardless of the data. (`src/kaleta/views/reports_canned/ytd_summary.py:40` → The shared report frame, or a ReportService method that returns the years with data)

**Live behaviour**

- none beyond a one-shot 0.01 s ui.timer that reloads the data after the year changes

**Browser state**

- app.storage.user['dark_mode']: read, chart colours

**Watch out for**

- The pie tooltip's percentage is a share of the ten listed categories, not of all expenses, when there are more than ten.
- For a past year the page shows the full year, although the title says year to date.
- No page scenario or e2e test covers it.

**Scenarios:** KAL-API-016 (API endpoint only)

**End-to-end tests:** none

## `/reports/builder` {#page-reports-builder}

Ad-hoc report builder (artboard 3e): the query is a clickable sentence (measure, grouping, optional second dimension, types, period, top N, derived columns) plus account and category filters. The result is drawn as ranked rows, line, pie, donut, table or pivot, and queries can be saved, reopened and deleted from the left rail.

**Verdict:** port, size XL. It is reachable from the /reports landing page (views/reports_canned/landing.py:44) and is the only screen with user-defined grouping, pivots and saved reports. No duplicate was found.

**View files**

- `src/kaleta/views/reports/__init__.py`
- `src/kaleta/views/reports/page.py`
- `src/kaleta/views/reports/config_zone.py`
- `src/kaleta/views/reports/sentence.py`
- `src/kaleta/views/reports/chart_zone.py`
- `src/kaleta/views/reports/chart_options.py`
- `src/kaleta/views/reports/palette.py`
- `src/kaleta/views/reports/constants.py`

**Service calls**

- read: `AccountService.list`, `CategoryService.list`, `CategoryService.build_option_labels`, `TransactionService.count`, `SavedReportService.list`, `SavedReportService.get`, `SavedReportService.execute`
- write: `SavedReportService.create`, `SavedReportService.delete`

**API gaps**

- `SavedReportService.execute`: No route runs a ReportConfig: api/v1/reports.py has only the canned reports. ReportConfig, ReportResult, PivotResult and DerivedResult are dataclasses, so request and response schemas are missing too.
- `SavedReportService.list / SavedReportService.get`: No saved-report routes exist in api/v1. SavedReportResponse exists but no router uses it, and it carries config as an opaque JSON string instead of a typed object.
- `SavedReportService.create`: No POST route. SavedReportCreate accepts any string as name and as config, so an API write would store an empty name or invalid config.
- `SavedReportService.delete`: No DELETE route, and the service silently ignores an unknown id, so a route needs its own 404. There is no update either, on the page or in the service.
- `TransactionService.count`: No count-only endpoint. GET /transactions/ returns the total in its paged envelope, so a request for a small page works but also loads rows; the need is met, not blocked.
- `CategoryService.build_option_labels`: GET /categories/?type=expense returns the categories with parent data, but not the hierarchical 'Parent → Child' option labels, so the client would rebuild them.

**Rules to move out of the view**

- A saved report needs a non-blank name, which is trimmed before saving; no schema enforces it. (`src/kaleta/views/reports/page.py:86` → SavedReportCreate (schemas/report.py))
- Default query of a new report: expense by category, sum, this year, top 10, bar, 3-period window. It repeats the ReportConfig defaults. (`src/kaleta/views/reports/constants.py:106` → A Pydantic ReportConfig schema with the defaults)
- Chart eligibility: pie and donut cannot draw a second dimension, and line needs a time dimension as series. The service does not enforce it. (`src/kaleta/views/reports/constants.py:90` → SavedReportService / ReportConfig schema, exposed as options metadata)
- When the grouping or series changes and the current chart cannot draw the query, the chart type falls back to bar. (`src/kaleta/views/reports/page.py:194` → ReportConfig normalisation in SavedReportService)
- The second dimension may not equal the grouping: choosing the same grouping clears the series, and a drop of the same field is refused. The service only rejects it with an error at run time. (`src/kaleta/views/reports/page.py:204` → ReportConfig schema validator)
- At least one transaction type must stay selected; the service treats an empty list as no type filter. (`src/kaleta/views/reports/page.py:229` → ReportConfig schema (minimum length 1))
- top_n is clamped to 0-100, where 0 means no limit; the service has no upper bound. (`src/kaleta/views/reports/config_zone.py:207` → ReportConfig schema)
- Change and moving average need a month or year axis. The view asks ReportConfig.active_columns, which an SPA cannot call. (`src/kaleta/views/reports/constants.py:75` → SavedReportService, returned as options metadata or in the run response)
- top_n is ignored on a one-dimensional trend report, so the control is disabled and reads 'all periods'. This restates SavedReportService._limit. (`src/kaleta/views/reports/sentence.py:108` → SavedReportService (one shared rule, with a flag in the response))
- The result total is the sum of values, and no total, Total column or footer is shown for the average measure. (`src/kaleta/views/reports/sentence.py:215` → SavedReportService.execute result (nullable total))
- Each bar row's share is its absolute value over the sum of absolute values, zero when the total is zero. It duplicates report_columns.shares. (`src/kaleta/views/reports/sentence.py:247` → services/report_columns.py, returned with every one-dimensional result)
- The pivot's grand total is summed in the view from the series totals. (`src/kaleta/views/reports/chart_zone.py:283` → PivotResult (grand_total))
- Service labels use NUL-prefixed sentinels (uncategorised, no institution, other, weekday ordinal, type) that the view parses and translates. (`src/kaleta/views/reports/chart_zone.py:58` → Run response schema: typed labels (kind plus value) instead of sentinels)
- Only expense categories are offered in the category filter, whichever transaction types are selected. (`src/kaleta/views/reports/page.py:60` → CategoryService or options metadata (the SPA can use ?type=expense))

**Live behaviour**

- No timers or background tasks. Run is a single awaited query with a spinner, not automatic on edit; opening a saved report runs it at once. Every edit, drop and focus restore goes through the NiceGUI websocket (native drag events, emit_and_refocus).

**Browser state**

- dark_mode (read only: selects the ECharts palette)

**Watch out for**

- Saved configs are encrypted free-form JSON, some written before series, columns and window existed. A strict schema must still load them (KAL-RPT-007), as ReportConfig.from_dict does.
- The result title, total rule and chart type come from the current state, not from the query that ran. After an unrun edit, a redraw can label the old result with the new query; the SPA should keep the executed config with the result.
- The page shows raw str(exc) for any exception from a run (page.py:78), which the SPA should replace with the API error envelope. An invalid custom date would reach date.fromisoformat unvalidated.
- The sentence relies on translated fragments with different punctuation and word order in English and Polish, and on drag, menu and keyboard paths that KAL-RPT-001 and KAL-UIX-011 test.
- KAL-RPT-012 is covered by an integration test of the view (tests/integration/test_reports_i18n_display.py), not by e2e, so that coverage must be rebuilt when the view is deleted.

**Scenarios:** KAL-RPT-001, KAL-RPT-002, KAL-RPT-003, KAL-RPT-004, KAL-RPT-005, KAL-RPT-006, KAL-RPT-007, KAL-RPT-008, KAL-RPT-009, KAL-RPT-010, KAL-RPT-011, KAL-RPT-012, KAL-UIX-011

**End-to-end tests:** `tests/e2e/test_reports_builder.py`, `tests/e2e/test_pointer_only_controls.py`

## `/net-worth` {#page-net-worth}

Shows net worth with 30-day and year-to-date deltas, a proportional balance-sheet bar, a 13-month stacked assets/liabilities chart and account tables per side. It is also the only place to add, edit and delete physical assets; holdings are listed read-only.

**Verdict:** port, size M. Linked from the sidebar and the dashboard quick actions, and the only UI for physical assets. /reports/net-worth-statement calls the same get_summary for three KPIs, an account table and a CSV export, and links here, so that report is the merge candidate, not this page.

**View files**

- `src/kaleta/views/net_worth.py`
- `src/kaleta/views/chart_utils.py`
- `src/kaleta/views/components/amount_label.py`
- `src/kaleta/views/components/icon_button.py`

**Service calls**

- read: `NetWorthService.get_summary`, `net_worth_service.balance_sheet_split` (module function), `TransactionService.format_net` (through `format_net_amount`, for the two deltas)
- write: `AssetService.create`, `AssetService.update`, `AssetService.delete`

**API gaps**

- `NetWorthService.get_summary`: GET /api/v1/net-worth/ returns only total_assets, total_liabilities, net_worth, total_investments, default_currency, prev_month_net_worth and has_unknown_rates. It lacks the accounts (type, institution, balance, balance_in_default, is_asset, rate_known), physical assets with ids, investments and monthly history, and it takes no history_months parameter.
- `NetWorthService.get_summary`: NetWorthSnapshotResponse also lacks delta_ytd, account_assets and total_physical_assets. The 30-day delta needs no new field: it is net_worth minus prev_month_net_worth, and the endpoint returns both.
- `net_worth_service.balance_sheet_split`: Module function, not a service method, that the view calls for the bar's percentages. No endpoint returns the split, including its None case and its clamping of negative sides to zero.
- `AssetService.create`: There is no assets router in api/v1. AssetCreate and AssetResponse schemas exist, but no POST uses them.
- `AssetService.update`: No PATCH endpoint. The service returns None for an unknown id instead of raising NotFoundError, so a route would have to turn that into a 404.
- `AssetService.delete`: No DELETE endpoint. The service returns False for an unknown id instead of raising NotFoundError.

**Rules to move out of the view**

- An owed balance is displayed as -abs(balance), so an overpaid card also reads as a debt. The rule is skipped for foreign-currency accounts, which show the raw balance (lines 306-310). (`src/kaleta/views/net_worth.py:85` → NetWorthService: a display balance on AccountSnapshot, exposed in the net worth response schema)
- Accounts are split by is_asset and ordered by absolute converted balance, largest first. (`src/kaleta/views/net_worth.py:293` → NetWorthService: ordered asset and liability account lists in the response)
- An empty name on edit silently keeps the old name, while an empty name on add is passed to AssetCreate and fails its min_length. The view catches neither error. (`src/kaleta/views/net_worth.py:447` → AssetCreate / AssetUpdate schemas (min_length is already there); the fallback can be dropped)
- An asset's value cannot be negative: only the number input's min=0 enforces it, and an empty value becomes 0. (`src/kaleta/views/net_worth.py:388` → AssetBase and AssetUpdate in schemas/asset.py (add ge=0 to value))
- The investments segment and section appear only when there is at least one non-archived holding (ADR-40). (`src/kaleta/views/net_worth.py:171` → Net worth response schema: an empty investments list already carries this, so no extra field is needed)

**Live behaviour**

- none. Asset writes refresh only the asset list; the headline, bar, chart and card total stay stale until the page is reloaded.

**Browser state**

- currency: read, default PLN, passed to get_summary as the default currency
- dark_mode: read, selects the chart colours

**Watch out for**

- Physical asset create, edit and delete have no KAL scenario and no e2e test, so characterisation tests are needed before the port.
- has_unknown_rates and rate_known are computed but never shown: a currency without a rate is counted 1:1 with no warning on the page.
- Physical asset values carry no currency and are added to the total as if they were in the default currency.
- The chart dives when a card is overpaid; the draft plan net-worth-chart-negative-liabilities changes the service split and should land before the port. net-worth-investments-placement is folded into this port and will differ from artboard 3b.
- MonthlyNetWorth.label is formatted with strftime on the server, so months follow the server locale; the API should return year and month instead.
- The default currency lives only in app.storage.user, so the SPA needs another source for it.
- The view catches no KaletaError or schema validation error on asset saves, so a failed save gives no handled message.

**Scenarios:** KAL-INV-003, KAL-INV-005, KAL-INV-007, KAL-NAV-004, KAL-UIX-002

**End-to-end tests:** `tests/e2e/test_investments.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_accessibility.py`

## `/investments` {#page-investments}

Lists investment holdings with units, cost, price, value and gain, plus totals per currency. The user adds holdings and purchases, sets prices by hand, links purchases to ledger rows, and archives or deletes holdings.

**Verdict:** port, size M. In the sidebar and linked from /net-worth, and the only UI for editing holdings; /net-worth shows a read-only list. Every service call already has a matching route in api/v1/holdings.py.

**View files**

- `src/kaleta/views/investments.py`

**Service calls**

- read: `InvestmentService.snapshots`, `InvestmentService.totals_by_currency`, `InvestmentService.contribution_candidates`
- write: `InvestmentService.create`, `InvestmentService.add_purchase`, `InvestmentService.set_valuation`, `InvestmentService.link_contribution`, `InvestmentService.unlink_contribution`, `InvestmentService.delete_purchase`, `InvestmentService.update`, `InvestmentService.delete`

**API gaps**

- None.

**Rules to move out of the view**

- The holding name is stripped and a whitespace-only name is refused; HoldingCreate's min_length=1 accepts a name made of spaces. (`src/kaleta/views/investments.py:270` → HoldingCreate and HoldingUpdate in schemas/holding.py (strip whitespace before min_length))
- The currency is stripped and upper-cased, and a blank one falls back to the user's default currency. The service only upper-cases, and the schema defaults to PLN. (`src/kaleta/views/investments.py:277` → HoldingCreate schema for normalisation; the default comes from the user's preference)
- The new-price dialog starts from the holding's current unit price and today's date. (`src/kaleta/views/investments.py:336` → None needed: HoldingSnapshotResponse.unit_price already supplies it)

**Live behaviour**

- none. Every successful write navigates to the page again, which reloads all data and collapses the open purchase lists.

**Browser state**

- currency: read, default PLN, prefills the currency of a new holding

**Watch out for**

- The link picker loads only the 50 newest candidates and the endpoint caps at 200 with no search or offset, so an older payment cannot be linked; this limit exists today.
- A load needs three requests (holdings, totals, candidates); candidates can wait until the link dialog opens.
- Deleting a purchase happens at once without confirmation, and deleting the last one leaves a holding with zero units.
- The view catches only KaletaError; a Pydantic error, such as a two-letter currency or too many decimals, is not handled, and the SPA must show the 422.
- Units have up to 8 decimals and prices up to 6, so the SPA must keep them as strings and not convert them to floats.
- No artboard was found for this page, and it is missing from the test_navigation.py group list and the accessibility page list. KAL-INV-006 to 009 are covered by integration tests, not e2e.
- An open chore asks for correcting or deleting a price here; the API supports it but the page has no price history.

**Scenarios:** KAL-INV-001, KAL-INV-002, KAL-INV-004, KAL-INV-006, KAL-INV-007, KAL-INV-008, KAL-INV-009, KAL-API-020, KAL-API-021, KAL-API-022

**End-to-end tests:** `tests/e2e/test_investments.py`

## `/credit` {#page-credit}

Two tabs, Cards and Loans, listing each credit card (owed, limit, utilization, minimum payment, next due date, status) and each loan (monthly payment, remaining, progress, first 6 schedule rows). Each tab has an add dialog; there is no edit or delete.

**Verdict:** port, size M. It is in the navigation and is the only screen for card and loan profiles; no other page duplicates it. The dashboard utilization widget shows only a subset of the card data.

**View files**

- `src/kaleta/views/credit.py`

**Service calls**

- read: `CreditService.list_cards`, `CreditService.list_loans`, `CreditService.amortisation`
- write: `AccountService.create`, `CreditService.create_card`, `CreditService.create_loan`

**API gaps**

- `CreditService.list_cards`: No credit router exists in src/kaleta/api/v1/. The CardView schema is ready to serve as the response model.
- `CreditService.list_loans`: No route; the LoanView schema is ready. personal_loans.py is a different domain (debts between people) and does not cover it.
- `CreditService.amortisation`: No route; AmortisationRow exists. The service returns an empty list for an account without a loan profile, so the route must decide on a 404, and a row limit would help because the page shows only 6 rows plus the count of the rest.
- `CreditService.create_card`: No route. CreditCardProfileCreate needs an existing account_id, so the page needs one endpoint that creates account and profile together; create_card does not check the account's type (planned in credit-card-existing-account). A second profile for the same account is stopped only by a unique constraint in the database, so it raises IntegrityError and the route must map that to a ConflictError.
- `CreditService.create_loan`: No route, with the same need for one combined account-and-profile endpoint, the same missing account type check, and the same IntegrityError to map for a second profile.
- `AccountService.create`: POST /api/v1/accounts/ covers this step alone, but using it from the SPA followed by a profile call would keep the write non-atomic.

**Rules to move out of the view**

- Adding a card is a two-step write: create a CREDIT account with the entered balance negated, then create the profile. Each service call commits separately, so a failed profile leaves an orphan account. (`src/kaleta/views/credit.py:181` → CreditService: one atomic method that creates account and card, with a combined create schema)
- Adding a loan is a two-step write: create a CREDIT account with balance = -principal, then create the loan profile, also in two commits. (`src/kaleta/views/credit.py:336` → CreditService: one atomic method that creates account and loan, with a combined create schema)
- The amount owed is entered as a positive number (field minimum 0) and the sign is flipped on save; no schema states this convention. (`src/kaleta/views/credit.py:186` → Combined card create schema (owed balance >= 0) and CreditService)
- APR is limited to 100 only by the input widgets; the card and loan schemas have only a lower bound. (`src/kaleta/views/credit.py:139 and src/kaleta/views/credit.py:287` → schemas/credit.py: le=100 on apr)
- The name is trimmed and a blank one refused; AccountBase has min_length=1 but does not strip, so a name of spaces passes the schema. (`src/kaleta/views/credit.py:166 and src/kaleta/views/credit.py:319` → schemas/account.py or the combined create schemas)
- A blank loan start date defaults to today. (`src/kaleta/views/credit.py:329` → Combined loan create schema or CreditService)
- Utilization bands: 70% and above is high, 30% and above is medium, otherwise low. The same thresholds are repeated in dashboard_widgets/credit_utilization.py. (`src/kaleta/views/credit.py:46` → CreditService, as a level field on CardView)
- Loan progress is months elapsed divided by term. (`src/kaleta/views/credit.py:382` → LoanView: a progress field)

**Live behaviour**

- none; a save triggers a full page reload to refresh the lists.

**Browser state**

- None.

**Watch out for**

- KAL-NAV-004 and its e2e test only open this page, and no KAL scenario covers its content, so characterisation tests must be written before the port.
- The draft plan credit-card-existing-account changes the same dialog and create_card; leave-nicegui puts its service part before the port and its screen part in it.
- The page opens a new session per loan to fetch the full schedule and shows 6 rows; ported as is, that becomes one request per loan. Load the schedule when it is expanded.
- A loan's remaining balance comes from the schedule by elapsed months, not from the account's ledger balance, so the two can disagree; keep or change this deliberately.
- Only input parsing is inside the try block, so schema errors raised while saving (for example a name over 100 characters) are not shown to the user as a message.
- New accounts always get the default currency PLN because the dialog has no currency field.
- No artboard in docs/design/restyle/artboards is dedicated to this page, so there is no spec to check the port against.

**Scenarios:** KAL-NAV-004 (reaching the page only)

**End-to-end tests:** `tests/e2e/test_navigation.py`

## `/credit-calculator` {#page-credit-calculator}

Stand-alone loan simulator for equal or decreasing installments with an optional extra monthly payment. It shows summary cards, savings from overpayment, a balance chart and the full payment schedule; nothing is saved.

**Verdict:** port, size M. It is in the navigation, has its own scenarios and e2e file, and simulates hypothetical loans, which /credit does not do. Only the annuity formula overlaps with CreditService.

**View files**

- `src/kaleta/views/credit_calculator.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- None.

**API gaps**

- `(none: loan simulation)`: The page calls no service and no endpoint computes a simulation. A stateless calculation endpoint with request and response schemas is needed, unless the owner accepts the maths in TypeScript.

**Rules to move out of the view**

- Equal-installment monthly payment (annuity formula with a zero-rate branch), in float. CreditService already has compute_monthly_payment in Decimal. (`src/kaleta/views/credit_calculator.py:21` → Reuse compute_monthly_payment in services/credit_service.py)
- Equal-installment schedule with a monthly overpayment capped at the remaining balance, a shorter last payment and an early stop. The service's amortisation_schedule supports no overpayment. (`src/kaleta/views/credit_calculator.py:28` → CreditService or a new loan simulation service, in Decimal)
- Decreasing-installment schedule: fixed principal part plus interest on the balance, with the same overpayment handling. It exists nowhere else. (`src/kaleta/views/credit_calculator.py:81` → CreditService or a new loan simulation service, in Decimal)
- The schedule starts in the current month, dated to the first day. (`src/kaleta/views/credit_calculator.py:39 and src/kaleta/views/credit_calculator.py:93` → Loan simulation service, with an optional start date in the request schema)
- Input limits exist only on the widgets: amount from 1000, rate 0 to 50, term 1 to 600 months, extra payment from 0. (`src/kaleta/views/credit_calculator.py:154` → New simulation request schema)
- A calculation is refused when amount, rate or term is zero or less, so a 0% loan is rejected although the formula handles it (KAL-CRD-008). (`src/kaleta/views/credit_calculator.py:216` → New simulation request schema (rate > 0))
- Totals: total interest and total cost are summed from the schedule without overpayment, along with first and last installment and the actual term. (`src/kaleta/views/credit_calculator.py:227` → New simulation response schema, computed in the service)
- Overpayment savings: months saved and interest saved are the difference between the schedules with and without the extra payment. (`src/kaleta/views/credit_calculator.py:275` → New simulation response schema, computed in the service)

**Live behaviour**

- none; the Calculate button recomputes on the server through the NiceGUI websocket, with no timers or long work.

**Browser state**

- dark_mode: read only, to pick chart colours

**Watch out for**

- The BDD text is ahead of the code: there is no loan type select (KAL-CRD-001 to 003), no comparison summary (KAL-CRD-004) and no lump-sum overpayment (KAL-CRD-006, tagged @manual). The owner should decide whether to correct the scenarios or build the features.
- KAL-CRD-007 expects an error on the Loan Amount field, but the page shows only one general message in place of the results.
- The view computes in float and CreditService in Decimal with a different last-payment rule, so moving to the service can change results by small amounts; pin expected values first.
- The e2e tests check only that labels are visible, never amounts, so they would not catch a calculation error in the port.
- The currency is hard-coded as PLN, month names use strftime %b and the loan term uses literal y and m, so these texts are not translated.
- test_dashboard_desktop.py uses this page only as a host with a text field for the command palette test (KAL-NAV-008), so that test must keep working or move.
- A term of up to 600 months needs a virtually scrolled table in the SPA too.

**Scenarios:** KAL-CRD-001, KAL-CRD-002, KAL-CRD-003, KAL-CRD-004, KAL-CRD-005, KAL-CRD-006, KAL-CRD-007, KAL-CRD-008, KAL-NAV-004 (reaching the page only)

**End-to-end tests:** `tests/e2e/test_credit_calculator.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_dashboard_desktop.py`

## Overlaps {#overlaps}

- Merge candidate, confirmed: /reports/cash-flow into /reports/income-statement. cash_flow_statement calls income_statement and only renames the two lists; it also drops loans_in and loans_out (report_service.py:738-751).
- Merge candidate, confirmed: /reports/net-worth-statement into /net-worth. Both call get_summary with history_months=13 and the same stored currency (net_worth_statement.py:25-27, net_worth.py:547-550). They show liabilities differently: the statement prints the raw balance_in_default, while /net-worth prints -abs(balance) for accounts in the default currency (net_worth_statement.py:71, net_worth.py:96 and :309).
- Merge candidate, confirmed with a rule conflict: /reports/budget-variance into the /budgets Realization tab. Budget variance includes uncategorised spending and never marks unbudgeted spending as over (report_service.py:165 and :772-774). Realization leaves uncategorised out, and its API documents unbudgeted spending as over (budget_service.py realization_for_month, category_id.isnot(None); api/v1/budgets.py:77).
- Top merchants: the dashboard widget and /reports/top-merchants call the same method over different windows. The widget leaves today out, the report includes it (dashboard_widgets/top_merchants.py:31, reports_canned/top_merchants.py:45).
- Average savings rate: the dashboard skips months without income and drops the current month (dashboard.py:372 and :400). /reports/savings-rate counts months without income as 0% and includes the current month (savings_rate.py:54, report_service.py:406-428).
- The 20% savings target is written in four places: dashboard_widgets/constants.py:11, dashboard_widgets/savings_rate_kpi.py:32 (legacy widget), reports_canned/savings_rate.py:62 and :114.
- Credit utilization bands of 30% and 70% are repeated in views/credit.py:46-51 and dashboard_widgets/credit_utilization.py:39. The rows already note this.
- Largest transactions: the dashboard widget asks for expenses only, while /reports/largest-transactions passes no type and also lists income (dashboard_widgets/largest_transactions.py, tx_type=EXPENSE; reports_canned/largest_transactions.py:34-36). One endpoint needs an explicit type parameter.
- Balance figures: the dashboard total adds account balances without currency conversion, while net worth converts them, and the dashboard shows both (report_service.py:432-434, net_worth_service.py:266).
- Loan payment formula: /credit uses compute_monthly_payment in Decimal, and /credit-calculator has its own float version (credit_service.py:204, credit_calculator.py:21).
- The year selector (current year and five back) has four copies: scaffold.py:28, money_flow.py:177, yoy.py:46 and ytd_summary.py:40. One shared SPA report frame can replace them.
- /reports/spending-by-category overlaps with the default query of /reports/builder (expense by category, sum, bar or donut with shares). The builder defaults to this year and a top 10, and has no CSV export in its page code. It could become a saved preset, but that is the owner's decision; the current port verdict is also reasonable.
