# Screens: planning

Details behind the [screen inventory](../screen-inventory.md). Read from the code at
`c075dfbb` on 2026-12-21 by one agent per screen, then checked by another.

## `/budgets` {#page-budgets}

Three tabs: Overview (budget against actual over a preset range, chart and table), Realization (default; one month's plan, actual and pace per category) and Plan (editable 12-month grid with past years as reference rows). A title button also opens a dialog that adds or edits budgets for the current budget period.

**Verdict:** port, size XL. It is a main navigation destination and the only host of the annual planning grid. budgets/ is about 860 lines and the Plan tab in budget_plan/ about 930 more, so port both as one screen, possibly in two pull requests; /budget-plan is only a 302 to ?tab=plan, kept for one release.

**View files**

- `src/kaleta/views/budgets/__init__.py`
- `src/kaleta/views/budgets/page.py`
- `src/kaleta/views/budgets/overview.py`
- `src/kaleta/views/budgets/chart.py`
- `src/kaleta/views/budgets/realization.py`
- `src/kaleta/views/budgets/dialogs.py`
- `src/kaleta/views/budgets/helpers.py`
- `src/kaleta/views/budgets/constants.py`
- `src/kaleta/views/budget_plan/__init__.py`
- `src/kaleta/views/budget_plan/panel.py`
- `src/kaleta/views/budget_plan/toolbar.py`
- `src/kaleta/views/budget_plan/grid.py`
- `src/kaleta/views/budget_plan/dialogs.py`
- `src/kaleta/views/budget_plan/helpers.py`
- `src/kaleta/views/budget_plan/constants.py`
- `src/kaleta/views/settings/user_prefs.py`

**Service calls**

- read: `BudgetService.range_summary`, `BudgetService.realization_for_month`, `BudgetService.monthly_summary`, `CategoryService.list`, `CategoryService.build_option_labels`, `BudgetService.load_annual_plan_grid`, `BudgetService.get_by_category_period`, `budget_service.date_range_for_key (module function)`, `budget_service.format_date_range_label (module function)`, `budget_service.RealizationTotals.of`, `budget_service.category_yearly_total (module function)`, `budget_service.per_month_from_yearly_total (module function)`
- write: `BudgetService.upsert`, `BudgetService.delete`, `BudgetService.delete_all_for_category_year`, `BudgetService.copy_forward`

**API gaps**

- `BudgetService.load_annual_plan_grid`: No endpoint returns the annual grid. GET /budgets/?year= gives planned rows only; per-month actuals, last December's actuals, reference years, totals, row order and the over-budget flags are missing, and no response schema exists for AnnualPlanGrid.
- `BudgetService.delete_all_for_category_year`: No route clears one category's budgets for a year. The API deletes one budget id at a time, so a client would need a list call and up to 12 separate deletes.
- `BudgetService.get_by_category_period + BudgetService.delete`: No lookup or delete by category, month and year. The client must GET /budgets/?year=&month= (no category_id filter), find the id, then DELETE it; POST /budgets/ refuses amount 0, so saving zero cannot clear a cell.
- `BudgetService.upsert (12 months, from a monthly amount or a yearly total)`: POST /budgets/bulk can write the 12 rows in one statement, but it takes ready monthly amounts. No endpoint takes a yearly total and splits it, so the split and rounding would move to the client.
- `date_range_for_key (Overview presets)`: GET /budgets/summary takes only explicit start and end dates. It has no preset key such as this_quarter or last_5_years, and nothing else in the API resolves one.
- `budget_period_for`: No budget endpoint returns the current budget period, and the budget_month_start_day preference lives only in NiceGUI's app.storage.user. GET /api/v1/session in the draft plan spa-session-writes could carry it.

**Rules to move out of the view**

- Saving a grid cell above 0 upserts the budget; saving 0 or an empty value deletes the existing row. (`src/kaleta/views/budget_plan/dialogs.py:132` → BudgetService (set-or-clear method) and its endpoint)
- A yearly total must be above 0, is divided by 12, rounded to cents and written to all 12 months. The helper is in the service, but the check and the 12 separate commits are in the view. (`src/kaleta/views/budget_plan/dialogs.py:172` → BudgetService, as one atomic write)
- Setting one amount for all months requires an amount above 0 and writes 12 rows, each in its own commit. (`src/kaleta/views/budget_plan/dialogs.py:147` → BudgetService.bulk_upsert (POST /budgets/bulk))
- Copy forward takes the month before the target, with January taking December of the year before. MonthlyReadinessService already has the same rule (_prev_month and apply_stage_3, `src/kaleta/services/monthly_readiness_service.py:30`). (`src/kaleta/views/budget_plan/toolbar.py:93` → BudgetService.copy_forward (source defaults to the previous month), as the one implementation for both screens)
- The default copy target is the page's month but never January, so the source stays inside the planned year. (`src/kaleta/views/budget_plan/toolbar.py:83` → BudgetService or the annual grid response)
- The latest ticked year is the one being planned and earlier ones are reference; at least one year must stay ticked. This repeats split_plan_years in the service. (`src/kaleta/views/budget_plan/toolbar.py:46` → BudgetService.split_plan_years, returned as edit_year by a grid endpoint)
- When the page's period changes, earlier ticked years stay as reference and later ones are dropped. (`src/kaleta/views/budget_plan/panel.py:75` → BudgetService (year selection beside split_plan_years))
- The budget period for a day depends on the month start day: a day before it belongs to the previous month, with the start day clamped to 1-28. (`src/kaleta/views/settings/user_prefs.py:71` → BudgetService, with the start day in a stored preference schema)
- The add list offers only expense categories absent from the month's summary. That summary includes unbudgeted categories with spending, which appear under existing budgets at 0. (`src/kaleta/views/budgets/dialogs.py:41` → BudgetService (categories available to budget for a month))
- The title dialog accepts a new budget only from 1.00 up, while the schema and the Plan tab accept any amount above 0. Decide which limit is meant. (`src/kaleta/views/budgets/dialogs.py:51` → BudgetCreate in `src/kaleta/schemas/budget.py`)
- Realization rows are grouped by parent name, or by the category's own name when it has no parent. (`src/kaleta/views/budgets/realization.py:206` → BudgetRealizationResponse (group by parent_id, which the row already carries))
- Overview colours a percentage as over when the rounded text exceeds 100, instead of using the over_budget flag. (`src/kaleta/views/budgets/overview.py:81` → BudgetSummaryRow.over_budget (already in the schema))

**Live behaviour**

- No timers, background tasks or long work. Tab, period and save refreshes re-render over the websocket; injected JavaScript updates ?tab= and polls up to 60 times at 50 ms to focus a plan cell, and Alt+1/2/3 switches tabs.

**Browser state**

- dark_mode: read to pick the Overview chart's colours
- budget_month_start_day: read through budget_period_for to choose the opening year and month

**Watch out for**

- The title's edit dialog overlaps the Plan tab and is fixed to the period computed at page load, so it ignores the month selector, even when opened from the empty state of another month. The owner could drop it.
- In that dialog an existing row accepts 0 (budgets/dialogs.py:90), but BudgetCreate requires more than 0, so saving 0 raises an uncaught Pydantic error.
- Likely bug, from reading only: toolbar.py:123 calls int() on the select's raw event, which NiceGUI's own handler treats as a dict with a value index. Picking another copy target would then fail and leave the default; KAL-BUD-004 is @manual.
- KAL-BUD-011 expects a validation error and a revert for a negative amount. The code clamps it to the minimum of 0, and saving 0 deletes the budget.
- Splitting a yearly total rounds each month to cents, so the 12 months may not add up to it (1000.00 becomes 999.96).
- The budget month start day changes only which calendar month opens; realization still counts whole calendar months and uses the server's date for pace.
- used_pct and pace_delta are null in the API for spending without a plan, where the view shows an infinity sign and a full bar; the SPA must handle null.
- Overview's chart colours an unbudgeted category with spending as over, while the table shows 0.0% in the income colour.
- Several e2e tests rely on NiceGUI or Quasar markup and k-plan classes, so selectors need rewriting. Realization and Plan also have artboards 2b and 2c to match.

**Scenarios:** KAL-BUD-001, KAL-BUD-002, KAL-BUD-003, KAL-BUD-004, KAL-BUD-005, KAL-BUD-006, KAL-BUD-007, KAL-BUD-008, KAL-BUD-009, KAL-BUD-010, KAL-BUD-011, KAL-BUD-012, KAL-BUD-013, KAL-BUD-014, KAL-BUD-015, KAL-BUD-016, KAL-BUD-017, KAL-BUD-018, KAL-BUD-019, KAL-BUD-020, KAL-BUD-021, KAL-BUD-022, KAL-CMP-001, KAL-CMP-002, KAL-CMP-003, KAL-UIX-002, KAL-UIX-006

**End-to-end tests:** `tests/e2e/test_budgets_unified.py`, `tests/e2e/test_budget_realization.py`, `tests/e2e/test_budget_plan.py`, `tests/e2e/test_budget_vs_actual.py`, `tests/e2e/test_budget_comparisons.py`, `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_accessibility.py`

## `/budget-plan` {#page-budget-plan}

The route itself only answers a 302 to /budgets?tab=plan. The code beside it is the Plan tab's editor: a 12-month planned amount grid per expense category, with actuals, past-year reference rows, edit dialogs and copy-from-previous-month.

**Verdict:** merge, size L. The route is only a one-release 302 shim to /budgets?tab=plan (src/kaleta/views/budget_plan/__init__.py:19-31), and its docstring says it will be removed. Port the panel as the Plan tab of /budgets; the owner decides whether the old address keeps a redirect or is dropped. Size L is the 931-line panel; the route alone is trivial.

**View files**

- `src/kaleta/views/budget_plan/__init__.py`
- `src/kaleta/views/budget_plan/panel.py`
- `src/kaleta/views/budget_plan/toolbar.py`
- `src/kaleta/views/budget_plan/grid.py`
- `src/kaleta/views/budget_plan/dialogs.py`
- `src/kaleta/views/budget_plan/helpers.py`
- `src/kaleta/views/budget_plan/constants.py`
- `src/kaleta/views/budgets/page.py (hosts PlanPanel as the Plan tab)`

**Service calls**

- read: `BudgetService.load_annual_plan_grid`, `BudgetService.get_by_category_period`, `budget_service.category_yearly_total (module function)`, `budget_service.per_month_from_yearly_total (module function)`
- write: `BudgetService.upsert`, `BudgetService.delete`, `BudgetService.delete_all_for_category_year`, `BudgetService.copy_forward`

**API gaps**

- `BudgetService.load_annual_plan_grid`: No route or response schema for the annual grid. GET /budgets/?year= gives only planned rows; the monthly actuals per category, previous December, past-year reference rows, category order, totals and over-budget flags exist only as service dataclasses.
- `BudgetService.delete_all_for_category_year`: No route clears a category's year; the API only has DELETE /budgets/{id}, so a client would list the year and send up to 12 non-atomic deletes.
- `BudgetService.get_by_category_period + BudgetService.delete`: Clearing one cell needs a budget id. GET /budgets/ filters by year and month but not category_id, and POST /budgets/ rejects amount 0, so there is no set-or-clear by category, month and year unless the grid response carries budget ids.
- `BudgetService.upsert (12 times, fill all months and yearly spread)`: POST /budgets/bulk can write the 12 rows atomically, but the client must build them, and for the yearly spread must also divide and round. No endpoint takes a category, year and monthly or yearly amount.

**Rules to move out of the view**

- Saving a cell with an amount above 0 upserts it; 0 or empty deletes the existing row. (`src/kaleta/views/budget_plan/dialogs.py:132` → BudgetService (new set-or-clear cell method) with a request schema that allows 0)
- Fill all months writes the same positive amount to months 1-12, as 12 separately committed upserts. (`src/kaleta/views/budget_plan/dialogs.py:147` → BudgetService (new set-uniform-year method built on bulk_upsert))
- A yearly total is divided by 12, rounded to cents and written to 12 months, as 12 separately committed upserts; the division helper is in budget_service, the orchestration is in the view. (`src/kaleta/views/budget_plan/dialogs.py:172` → BudgetService (new spread-yearly-total method built on bulk_upsert))
- Fill and spread amounts must be above 0. BudgetCreate enforces this per row, but a yearly total has no schema, and a small total that rounds to 0.00 per month fails only at BudgetCreate. (`src/kaleta/views/budget_plan/dialogs.py:179` → New request schema in kaleta.schemas.budget)
- The yearly dialog's per-month preview repeats the divide-by-12 calculation in float instead of using per_month_from_yearly_total. (`src/kaleta/views/budget_plan/dialogs.py:109` → BudgetService.per_month_from_yearly_total rule, returned by the API or kept as display-only arithmetic)
- Copy source is the month before the target, with January taking December of the previous year. MonthlyReadinessService already has the same rule (_prev_month and apply_stage_3, `src/kaleta/services/monthly_readiness_service.py:30`). (`src/kaleta/views/budget_plan/toolbar.py:93` → BudgetService.copy_forward, as the one implementation for both screens, with a request that needs only the target)
- The default copy target is the page's month, but never January (February instead). (`src/kaleta/views/budget_plan/toolbar.py:83` → Small client default, or BudgetService if the API suggests the target)
- The latest selected year is the planned one and earlier ones are reference rows; at least one year stays selected. The service's split_plan_years holds the same rule. (`src/kaleta/views/budget_plan/toolbar.py:46` → Annual grid endpoint: return edit_year and reference_years from split_plan_years)
- Moving the planned year drops selected years at or after it and keeps earlier ones as references. (`src/kaleta/views/budget_plan/panel.py:75` → Client state in the Budgets screen; record it in the screen plan)
- The opening budget year and month depend on the user's budget-month start day (before that day, the previous month applies). It is computed in a view helper from browser-session storage. (`src/kaleta/views/settings/user_prefs.py:77` → BudgetService or a settings service, with the start day in a preferences schema)

**Live behaviour**

- No timers or background tasks. After each write the grid is reloaded over the websocket; a year change also refreshes the Realization tab, and the Realization pencil runs a browser script that polls up to 60 times at 50 ms to focus a cell.

**Browser state**

- budget_month_start_day: read by the host page through budget_period_for to choose the opening year and month; budget_plan/ itself reads no storage
- dark_mode: read by the host page for the Overview tab only, not by the plan panel

**Watch out for**

- The size and API work belong to the /budgets row; counting the panel in both rows would double the estimate.
- Four e2e files (test_budget_plan, test_budget_vs_actual, test_budget_comparisons, test_budgets_unified) open /budget-plan. The first three can move to /budgets?tab=plan. test_budgets_unified.py asserts the 302 itself, so removing the redirect also means changing that assertion and scenario KAL-BUD-018.
- Fill-all and yearly spread commit each month separately, so a failure midway leaves a partly written year.
- Yearly spread loses rounding cents: 1000.00 becomes 12 x 83.33 = 999.96, with no remainder month.
- The is_override accent never shows: budget_service sets it only when a month differs from uniform_monthly, which is non-null only when all 12 months are equal. Decide the intended rule before porting it.
- Clear all deletes a category's whole year from the menu with no confirmation dialog or undo.
- Scenarios KAL-BUD-007 (percentage mode) and KAL-BUD-010 (side-by-side years with a difference) describe behaviour this grid does not have; the e2e test citing KAL-BUD-010 checks the zero-amount warning instead.
- The grid is dense and cannot reflow: a 1020 px minimum width with sideways scrolling, context menus, and cells focused by script then opened with Enter all need care in the new table.

**Scenarios:** KAL-BUD-001, KAL-BUD-002, KAL-BUD-003, KAL-BUD-004, KAL-BUD-005, KAL-BUD-006, KAL-BUD-007, KAL-BUD-008, KAL-BUD-009, KAL-BUD-010, KAL-BUD-011, KAL-BUD-015, KAL-BUD-016, KAL-BUD-018, KAL-BUD-019, KAL-BUD-020, KAL-BUD-021, KAL-BUD-022, KAL-CMP-001, KAL-CMP-002, KAL-CMP-003, KAL-UIX-006

**End-to-end tests:** `tests/e2e/test_budget_plan.py`, `tests/e2e/test_budget_vs_actual.py`, `tests/e2e/test_budget_comparisons.py`, `tests/e2e/test_budgets_unified.py`, `tests/e2e/test_dialog_enter.py`

## `/wizard/budget-builder` {#page-wizard-budget-builder}

Edits the current year's plan as income, fixed and variable lines next to read-only rows pulled from planned transactions, subscriptions, loans and reserve funds. Apply previews a diff, then saves the plan and writes monthly budget rows.

**Verdict:** port, size M. It is reachable from the wizard hub (views/wizard.py:83) and is the only page that edits yearly plan lines. Annual review uses the same diff and apply, but only to carry a plan into the next year.

**View files**

- `src/kaleta/views/budget_builder.py`

**Service calls**

- read: `YearlyPlanService.get_payload`, `CategoryService.list`, `CategoryService.build_option_labels`, `WizardProjectionService.get_budget_builder_sources`, `YearlyPlanService.diff`
- write: `YearlyPlanService.apply`

**API gaps**

- `YearlyPlanService.get_payload`: No route under api/v1 reads a yearly plan. YearlyPlanPayload and YearlyPlanResponse schemas already exist.
- `WizardProjectionService.get_budget_builder_sources`: No route exposes the projection. The BudgetBuilderProjection and PulledRow schemas exist but carry only monthly amounts, no yearly figure or section totals.
- `YearlyPlanService.diff`: No preview endpoint. The BudgetDiff schema exists; the endpoint needs a YearlyPlanPayload in the body and writes nothing.
- `YearlyPlanService.apply`: No apply endpoint. POST /budgets/bulk only upserts Budget rows: it neither stores the yearly plan nor splits yearly amounts into months.
- `CategoryService.build_option_labels`: GET /categories/?type=expense covers the list, but CategoryResponse has no 'Parent → Child' label or that ordering. The client must build it from parent_id, or the API must add a label.

**Rules to move out of the view**

- A pulled row's yearly amount is its monthly amount times 12; a section total is typed lines plus pulled monthly amounts times 12. Rounding to a month first makes a yearly 100.00 read 99.96. (`src/kaleta/views/budget_builder.py:316` → WizardProjectionService / BudgetBuilderProjection (yearly amount per row, section totals))
- The same times-12 calculation is repeated for each pulled row. (`src/kaleta/views/budget_builder.py:340` → PulledRow schema (yearly_amount))
- The plan year is always the server's current calendar year; the user cannot pick another. (`src/kaleta/views/budget_builder.py:40` → Yearly plan endpoint (default year))
- A new variable line needs a category: it defaults to the first expense category, and adding is refused when there is none. (`src/kaleta/views/budget_builder.py:291` → YearlyPlanService (default); VariableLine already requires category_id)
- Apply is blocked when the diff adds or updates nothing: 'nothing to change' if unchanged rows exist, otherwise 'empty plan'. (`src/kaleta/views/budget_builder.py:455` → BudgetDiff schema (outcome field) / YearlyPlanService.diff)
- Blank names are ignored and the old name kept, and an empty amount becomes 0. The edits assign to models without re-validation, so the schema's length and minimum limits are not checked again here. (`src/kaleta/views/budget_builder.py:116` → IncomeLine, FixedLine and VariableLine in schemas/yearly_plan.py, enforced at the endpoint)
- Save is a preview-then-confirm write that applies exactly the payload the diff was computed from, once per confirm. (`src/kaleta/views/budget_builder.py:433` → YearlyPlanService.diff and apply endpoints)

**Live behaviour**

- none

**Browser state**

- None.

**Watch out for**

- _current_payload (budget_builder.py:62) omits reserves_lines and apply overwrites that column, so applying here empties any stored reserve lines. Annual review carries those lines forward, so decide whether to keep or fix this.
- The plan is saved only through Apply, which stops when no budget row changes. Edits limited to income lines or fixed lines without a category are therefore lost, with no draft save.
- Removing a line, or setting it to 0, does not clear budget rows written earlier: derive skips them and the diff does not report them.
- YearlyPlanService.apply commits the plan before BudgetService.bulk_upsert, so an unknown category leaves the plan saved and budgets unwritten. The view does not catch KaletaError.
- Section totals refresh only when a line is added or removed, not after an amount edit, and the diff dialog silently shows only the first 30 rows per group. A port should not copy either by accident.
- The projection returns English text from the service ('Loan #id', 'monthly (derived)', 'every N × ...'), and hrefs to other screens that must stay valid during the port.
- The e2e test counts NiceGUI socket 'event' emits to prove a single apply, so it must be rewritten to count API requests. No e2e covers line editing, pulled rows or the empty and no-change notices.

**Scenarios:** KAL-BBD-001, KAL-BBD-002, KAL-SUB-009

**End-to-end tests:** `tests/e2e/test_budget_builder_apply.py`

## `/payment-calendar` {#page-payment-calendar}

Month grid of unposted planned occurrences and projected subscription charges, with month KPIs, an overdue strip and a side panel for the selected day. From it the user posts, links, skips or un-skips occurrences and quick-adds a plan for a day.

**Verdict:** port, size L. It is in the main navigation and is the phone Plan tab (layout.py:91 and 154), and it alone offers the month grid, link-to-existing, skip and undo skip. /planned overlaps only in creating plans and posting due items, and each page links to the other.

**View files**

- `src/kaleta/views/payment_calendar.py`

**Service calls**

- read: `AccountService.list`, `CategoryService.list`, `CategoryService.build_option_labels`, `PlannedTransactionService.grid_for_month`, `PlannedTransactionService.skipped_between`, `PlannedTransactionService.link_candidates`, `WizardProjectionService.get_payment_calendar_sources`, `DayTotals.incoming`, `DayTotals.outgoing`, `DayTotals.net`
- write: `PlannedTransactionService.create`, `PlannedTransactionService.post_occurrence`, `PlannedTransactionService.post_occurrences`, `PlannedTransactionService.post_due`, `PlannedTransactionService.link_occurrence`, `PlannedTransactionService.skip_occurrence`, `PlannedTransactionService.unskip_occurrence`

**API gaps**

- `PlannedTransactionService.grid_for_month`: No month or cross-plan occurrences endpoint. GET /planned-transactions/{id}/occurrences covers one plan, does not exclude posted or skipped dates, and its response lacks planned_id, name, account_name and category_name; MonthGrid and DayAggregate are dataclasses with no Pydantic schema.
- `WizardProjectionService.get_payment_calendar_sources`: No endpoint returns projected subscription charges for a date window. The schemas PaymentCalendarProjection and SubscriptionCharge exist but no router uses them.
- `DayTotals.incoming / outgoing / net`: No endpoint returns the combined planned and subscription totals of a day. A month response should carry them per day.
- `PlannedTransactionService.skipped_between`: No endpoint lists skipped occurrences in a window, so an SPA could not offer Undo skip after a reload. Only the skip and unskip writes exist.
- `PlannedTransactionService.link_candidates`: No endpoint for a planned occurrence. The link candidates route in personal_loans.py serves loans only.
- `PlannedTransactionService.link_occurrence`: No endpoint links an existing transaction to an occurrence with the settled, already-linked and other-occurrence conflict checks.
- `PlannedTransactionService.post_occurrence`: No endpoint posts one occurrence. The service also does not check that the date is an occurrence of the plan, unlike skip and link, so an exposed write needs that refusal.
- `PlannedTransactionService.post_occurrences`: No batch endpoint posts exactly a given list of (planned_id, date) pairs in one all-or-nothing step, as the overdue strip button needs.
- `PlannedTransactionService.post_due`: No endpoint posts everything due with a lookback window and returns the count.
- `app.storage.user payment_calendar_overdue_days`: No API reads or writes this preference, which sets both the overdue window and the post-due lookback. It is not a service call, but the SPA needs it from somewhere.

**Rules to move out of the view**

- An occurrence is overdue only if its date is before the real today, sorted by date, because grid_for_month windows its overdue bucket against the browsed month. The KPI count and the strip both depend on this filter. (`src/kaleta/views/payment_calendar.py:152` → PlannedTransactionService.grid_for_month (overdue bucket) and a month response schema)
- An occurrence can be posted, linked or skipped from the day panel only when its date is today or earlier. No service method enforces this for posting. (`src/kaleta/views/payment_calendar.py:528` → PlannedTransactionService.post_occurrence, plus a can_post flag on the occurrence schema)
- The overdue and post-due window is the stored preference, or 30 days when it is missing or 0. The same fallback is repeated in planned_transactions.py:351 and auto_post.py:44. (`src/kaleta/views/payment_calendar.py:464` → A server-side user preference read by PlannedTransactionService callers)
- Merges three reads (month grid, subscription charges, skipped occurrences) for the first to last day of the month and groups charges and skips by day. (`src/kaleta/views/payment_calendar.py:792` → A payment calendar month service method and response schema)
- A day's net and marks combine planned occurrences with subscription charges; transfers and charges are neutral and count as neither inflow nor outflow direction in the dots. The arithmetic is already in DayTotals. (`src/kaleta/views/payment_calendar.py:125` → Month response schema with per-day in, out and net computed by DayTotals)
- Sign rule for an occurrence amount: income is plus, expense is minus, a transfer is unsigned. (`src/kaleta/views/payment_calendar.py:167` → Occurrence response schema (signed amount or direction field))
- Quick add requires a non-blank name after trimming. PlannedTransactionCreate sets only max_length=100, so the API accepts an empty name. (`src/kaleta/views/payment_calendar.py:299` → PlannedTransactionCreate (strip and min_length=1))
- Quick add always creates an active plan with interval 1 starting on the selected day, and defaults to the first account by name, expense and once. (`src/kaleta/views/payment_calendar.py:309` → PlannedTransactionCreate defaults cover interval and is_active; the start date and account defaults can stay in the client)
- The overdue button posts exactly the listed occurrences, not everything due, so its count matches what is written. (`src/kaleta/views/payment_calendar.py:485` → PlannedTransactionService.post_occurrences behind a batch endpoint)

**Live behaviour**

- No polling or background work. One-shot 0.01 s ui.timer calls run the refresh after a month change, and every write reloads the whole month; the shell's page_layout also schedules auto-post of due items once per session, which can write while this page loads.

**Browser state**

- payment_calendar_overdue_days: read only here (0 or missing means 30); written in Settings, Features. Used for the overdue window and the post-all-due lookback.

**Watch out for**

- The month KPIs come from MonthGrid totals and leave out subscription charges (lines 815-818), while day cells and the day panel include them, so the days do not add up to the month. The owner should say whether to keep this.
- The overdue bucket covers only days before the first of the browsed month, so an unposted item from earlier in the current month is missing from the strip and the count, and the list changes while paging. A port that fixes this changes behaviour.
- The quick-add save has no KaletaError handling, and a name over 100 characters raises an uncaught Pydantic error (lines 309-324). The SPA must show API 422 errors in the form.
- Quick add offers Transfer without a target account, so posting writes only the outgoing leg, and its category list is not narrowed by type as KAL-PLN-028 requires on /planned.
- The rules use the server's date.today(). An SPA using the browser date could disagree near midnight or in another time zone, so the API should return today or the flags.
- post_due commits one occurrence at a time, so a failure can leave a partial result, while post_occurrences is all-or-nothing. The new endpoints should state this.
- The e2e tests rely on data-day, data-kpi, k-day-panel, k-cal-day and NiceGUI class selectors, and KAL-UIX-008 needs focus to return to the day when the panel closes.
- Artboard docs/design/restyle/artboards/3c.html is the layout spec, and the view deliberately deviates from it (a post button per row, one footer button instead of two).

**Scenarios:** KAL-PLN-016, KAL-PLN-017, KAL-PLN-020, KAL-PLN-026, KAL-PLN-027, KAL-PLN-031, KAL-PLN-032, KAL-PLN-034, KAL-PLN-036, KAL-SAL-004, KAL-PLT-005, KAL-UIX-002, KAL-UIX-008

**End-to-end tests:** `tests/e2e/test_payment_calendar_accuracy.py`, `tests/e2e/test_planned_transactions.py`, `tests/e2e/test_pointer_only_controls.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_navigation.py`

## `/planned` {#page-planned}

Lists every planned or recurring transaction with its next occurrence, and lets the user add, edit, pause, delete and post due occurrences. A card above the table flags plans whose latest payment came in at a new price and offers to update them.

**Verdict:** port, size M. It is the only page found here with the full plan list and add/edit form, and the payment calendar, the ledger's upcoming-row dialog and two wizard services link to it. The payment calendar covers dated occurrences, so it overlaps on posting but does not replace this page.

**View files**

- `src/kaleta/views/planned_transactions.py`
- `src/kaleta/views/transactions/payee_field.py`
- `src/kaleta/views/components/submit_form.py`

**Service calls**

- read: `AccountService.list`, `PayeeService.list`, `CategoryService.list`, `CategoryService.build_option_labels`, `PlannedTransactionService.list`, `PlannedTransactionService.next_occurrence`, `PlannedPriceDriftService.detect`
- write: `PlannedPriceDriftService.accept`, `PayeeService.match_or_create_from_name`, `PlannedTransactionService.create`, `PlannedTransactionService.update`, `PlannedTransactionService.delete`, `PlannedTransactionService.toggle_active`, `PlannedTransactionService.post_due`

**API gaps**

- `PlannedTransactionService.next_occurrence`: PlannedTransactionResponse has no next-occurrence field. GET /planned-transactions/{id}/occurrences would mean one request per row and is limited to a 366-day window, so it misses a yearly plan with interval 2 or a start date further ahead.
- `PlannedTransactionService.post_due`: No route posts due occurrences; planned.py only lists, skips and unskips them. The page needs a post-due write for one plan that returns the number posted.
- `PlannedPriceDriftService.detect`: No route returns price drifts. The PlannedPriceDrift schema exists but no router uses it.
- `PlannedPriceDriftService.accept`: No dedicated route. PUT /planned-transactions/{id} with a new amount gives the same stored result, so this is needed only if accepting a drift should stay its own action.
- `PayeeService.match_or_create_from_name`: POST /payees/ always inserts a payee and does not match existing identities, and it commits on its own. PlannedTransactionCreate and PlannedTransactionUpdate take only payee_id, so a typed payee name cannot be resolved in the same transaction as the plan.

**Rules to move out of the view**

- A transfer's target account must differ from its source, and a non-transfer has no target. PlannedTransactionService.update enforces this through _check_target, but create does not call it, so on create only the view guards it. (`src/kaleta/views/planned_transactions.py:140` → PlannedTransactionService.create (call _check_target))
- The name is trimmed and must not be empty. PlannedTransactionCreate and PlannedTransactionUpdate set only max_length, so the API accepts an empty name. (`src/kaleta/views/planned_transactions.py:119` → PlannedTransactionCreate / PlannedTransactionUpdate schema)
- A plan's category must match its type (income or expense), and a transfer has none. The view enforces it by narrowing the options and clearing the choice; the service only checks that the category exists. (`src/kaleta/views/planned_transactions.py:83` → PlannedTransactionService.create / update)
- Saving is a multi-step write: a typed payee name is matched or created in the same session as the plan, so a refused plan leaves no stray payee. (`src/kaleta/views/planned_transactions.py:162` → PlannedTransactionService.create / update, with a payee_name field in the schemas)
- The post-due lookback window comes from the user's setting, and 0 or a missing value falls back to 30 days. The same expression is repeated in auto_post.py and payment_calendar.py. (`src/kaleta/views/planned_transactions.py:351` → A server-side user preference read by PlannedTransactionService.post_due or its route)
- An end date that cannot be parsed is silently dropped, which saves an open-ended plan. No schema or service check requires the end date to be on or after the start date. (`src/kaleta/views/planned_transactions.py:134` → PlannedTransactionCreate / PlannedTransactionUpdate schema)

**Live behaviour**

- none in the page itself; the list reloads after each write and nothing polls. The shared page_layout runs a one-shot timer that may auto-post due plans once per session (auto_post.py), which belongs to the shell.

**Browser state**

- payment_calendar_overdue_days: read as the lookback window for "Post due"; never written here

**Watch out for**

- KAL-PLN-004 (@manual) describes an "Occurrences" count and "6 remaining occurrences", but the view, the schemas and the form have no such field. The owner should correct the scenario or plan the feature.
- KAL-PLN-005 expects the list to show the end date and KAL-PLN-006 expects source and destination, but the table has neither an end-date nor a target-account column.
- post_due considers only active plans inside the lookback window, so "Post due" on a paused plan reports nothing to post. The button is still shown for paused plans.
- The amount and interval fields round on Enter through sanitize(), and test_dialog_enter.py expects 49.006 to save as 49.01. The schema refuses more than two decimals, so the SPA must round before it sends.
- freq_label is imported by views/transactions/planned_dialog.py, so the cadence wording must be shared with the ledger port.

**Scenarios:** KAL-PLN-001, KAL-PLN-002, KAL-PLN-003, KAL-PLN-004, KAL-PLN-005, KAL-PLN-006, KAL-PLN-007, KAL-PLN-008, KAL-PLN-009, KAL-PLN-010, KAL-PLN-015, KAL-PLN-028, KAL-PLN-029, KAL-PLN-030, KAL-REC-004, KAL-UIX-006, KAL-UIX-007

**End-to-end tests:** `tests/e2e/test_planned_transactions.py`, `tests/e2e/test_planned_payee_target.py`, `tests/e2e/test_planned_category_by_type.py`, `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_icon_button_names.py`, `tests/e2e/test_irregular_fund.py`

## `/forecast` {#page-forecast}

Shows one account's (or all accounts') balance history and a 30/60/90-day forecast with a confidence band, four KPIs, a 14-day table and the planned transactions in the period. The user can lay one-off what-if amounts over the line and, when Prophet is installed, choose a conservative/baseline/optimistic preset.

**Verdict:** port, size L. The page is reachable from the sidebar (views/layout.py:110), the dashboard quick action and the what-if wizard. The wizard (/wizard scenarios, KAL-WIF) overlaps in chart and one-off amounts, but it lacks presets, the 14-day table and the planned list, so a merge is an owner option rather than a proven duplicate. Size is L from about 1,050 lines of page and chart code; I did not raise it to XL because the calculations already live in the service.

**View files**

- `src/kaleta/views/forecast.py`
- `src/kaleta/views/components/forecast_chart.py`
- `src/kaleta/views/chart_utils.py`
- `src/kaleta/views/components/amount_label.py`

**Service calls**

- read: `ForecastService.available_accounts`, `ForecastService.forecast_account`, `forecast_service.apply_preset (module function)`, `forecast_service.apply_scenarios (module function)`, `forecast_service.forecast_kpis (module function)`, `forecast_service.default_scenario_date (module function)`, `forecast_service.point_shifted_by (module function, via forecast_chart)`, `forecasters.is_prophet_available (module function)`, `TransactionService.format_signed_amount (static, via amount_label)`, `TransactionService.format_net (static, via amount_label)`

**API gaps**

- `ForecastService.forecast_account (planned_occurrences)`: GET /api/v1/forecast/balance drops result.planned_occurrences, so the 'Planned in period' table (date, name, category, signed amount, type) has no source. planned.py only lists occurrences per plan (/planned-transactions/{pt_id}/occurrences), so the SPA would need one request per plan.
- `forecast_service.apply_scenarios`: The endpoint takes no what-if shifts (label, date, amount) and always returns unshifted points and KPIs. The SPA must repeat the cumulative shift in TypeScript, or the API needs a request that accepts shifts.
- `forecast_service.apply_preset`: The preset is supported, but one response holds one preset only. Conservative/optimistic plus the dotted baseline reference line needs two requests; the second normally hits the forecaster cache but still repeats the database queries.
- `forecasters.is_prophet_available`: forecaster_model comes back only with a finished forecast. The page needs it before the first run, to show or hide the preset toggle, pick the 'running' text and choose between auto-run and explicit Re-run.
- `forecast_service.default_scenario_date`: No field gives the default date for a new what-if entry. It can be derived from the returned points, but only by repeating the rule in the client.

**Rules to move out of the view**

- What-if and preset composition order: apply the preset first, then the scenarios, and build the reference line from the raw forecast plus the same scenarios only when the preset is not baseline. KPIs are read from the composed result. (`src/kaleta/views/forecast.py:610` → ForecastService (one composed result) and schemas/forecast.py)
- Validation of a what-if entry: label, valid ISO date and numeric amount are all required. An amount of 0 is accepted, and so is a date with no forecast point, which then moves nothing. (`src/kaleta/views/forecast.py:442` → new ScenarioShift request schema in schemas/forecast.py)
- Stored what-if entries that cannot be parsed are skipped one by one instead of failing the forecast. (`src/kaleta/views/forecast.py:162` → ScenarioShift request schema, or the SPA's loader if entries stay in the browser)
- Allowed horizons are 30, 60 and 90 days with 60 as default; a remembered value outside that list falls back to 60. The API accepts any 1 to 720. (`src/kaleta/views/forecast.py:112` → schemas/forecast.py (published options), or kept as a UI choice)
- When a rerun is needed: account and horizon changes rerun automatically with the naive model but only mark the result stale with Prophet, while presets and what-ifs never trigger a forecast. (`src/kaleta/views/forecast.py:115` → SPA store logic, driven by a forecaster capability field from the API)
- Default date for a new what-if is the first forecast point from today on, falling back to today when there is no usable run. (`src/kaleta/views/forecast.py:483` → ForecastResponse field, using the existing default_scenario_date)

**Live behaviour**

- The forecast runs on load through a 0.05 s one-shot timer, and control changes are debounced by 0.3 s on the naive path. The model runs in a thread-pool executor (the view's comments put Prophet at several seconds), with a skeleton, one run at a time, one queued rerun and a check that the page is still open. No polling or server push.

**Browser state**

- forecast_account: selected account id or "all" (read and written)
- forecast_horizon: 30, 60 or 90 (read and written)
- forecast_preset: conservative, baseline or optimistic (read and written)
- forecast_scenarios: list of {label, date, amount} what-if entries (read and written); user-entered financial data kept only here
- dark_mode: read only, picks the chart colours

**Watch out for**

- Scenarios KAL-FCT-004, KAL-FCT-005, KAL-FCT-006, KAL-FCT-008, KAL-PLN-013 and KAL-PLN-014 (all @manual) describe an account subset, an 'Include planned transactions' toggle and a zero-balance warning that the view does not have. The owner must decide whether to build or retire them before the port.
- forecast_scenarios lives only in app.storage.user, so existing entries are lost at cutover unless migrated. Where they are kept next is also a privacy decision, because they hold labels and amounts.
- A what-if shifts the line only if its date equals a forecast point; a saved date that falls before the first point silently stops counting. A TypeScript copy could easily diverge from this.
- Forecast points start the day after the last transaction, but planned occurrences are fetched from tomorrow to today + horizon (forecast_service.py:390). On a quiet account the planned table can list items beyond the end of the chart, and the 'next 14' rows can be in the past.
- _forecast_cache is never invalidated until restart (docs/plans/chores.md:977), so Re-run can return a stale model result after new transactions.
- A Prophet run is a single slow HTTP request in the SPA: it needs cancellation or latest-wins handling, and proxy timeouts need checking. KAL-FCT-012 (the Prophet path) is still @planned and unverified.
- forecast_chart is shared with the what-if wizard, and it passes a JavaScript formatter through NiceGUI's ':' prefix. Port it as one shared Vue component and keep the NiceGUI version until the wizard is ported too.
- The service computes in floats while the API returns decimal strings, so client-side shifts need decimal arithmetic to keep KAL-FCT-011's exact 5000.00 difference.

**Scenarios:** KAL-FCT-001, KAL-FCT-002, KAL-FCT-003, KAL-FCT-004, KAL-FCT-005, KAL-FCT-006, KAL-FCT-007, KAL-FCT-008, KAL-FCT-009, KAL-FCT-010, KAL-FCT-011, KAL-FCT-012, KAL-FCT-013, KAL-PLN-007, KAL-PLN-013, KAL-PLN-014

**End-to-end tests:** `tests/e2e/test_forecast.py`, `tests/e2e/test_navigation.py`

## `/wizard/subscriptions` {#page-wizard-subscriptions}

Lists tracked subscriptions with monthly and yearly totals, 30-day renewals and 90-day charges by purpose category. Also offers detected recurring charges to track, turn into a planned transaction or dismiss, and add, edit, mute, cancel, reactivate, re-file and delete actions.

**Verdict:** port, size L. It is in the main navigation, is linked from the wizard hub, notifications and the Needs attention widget, and is the only screen that manages subscriptions. The unplanned radar is a sibling for slow rhythms, not a duplicate (docs/bdd.md, Recurring Payment Detection).

**View files**

- `src/kaleta/views/subscriptions/__init__.py`
- `src/kaleta/views/subscriptions/constants.py`
- `src/kaleta/views/subscriptions/dialogs.py`
- `src/kaleta/views/subscriptions/helpers.py`
- `src/kaleta/views/subscriptions/page.py`
- `src/kaleta/views/subscriptions/rows.py`

**Service calls**

- read: `CategoryService.default_purpose_children`, `CategoryService.list_subscription_children`, `CategoryService.get_subscriptions_root`, `CategoryService.build_option_labels`, `SubscriptionService.list`, `SubscriptionService.totals`, `SubscriptionService.detect_candidates`, `SubscriptionService.upcoming_renewals`, `SubscriptionService.subscription_transactions_grouped`, `SubscriptionService.purpose_child_index_map`, `SubscriptionService.count_refilable`, `subscription_service.parse_subscription_form (module function)`, `subscription_service.suggest_purpose_index (module function)`, `subscription_service.category_group_monthly_total (module function)`, `subscription_service.build_notes_preview (module function)`
- write: `CategoryService.ensure_subscriptions_root_and_children`, `SubscriptionService.settle_due_cancellations`, `SubscriptionService.create`, `SubscriptionService.update`, `SubscriptionService.refile`, `SubscriptionService.delete`, `SubscriptionService.create_from_candidate`, `SubscriptionService.create_planned_from_candidate`, `SubscriptionService.dismiss_candidate`, `SubscriptionService.mute_one_cycle`, `SubscriptionService.cancel`, `SubscriptionService.reactivate`

**API gaps**

- `SubscriptionService.totals`: No endpoint; the SubscriptionTotals schema exists but no route returns it.
- `SubscriptionService.detect_candidates`: No endpoint. The DetectorCandidate schema exists, but it has no suggested purpose category and the detector window must be passed or read server-side.
- `SubscriptionService.create_from_candidate`: No endpoint. POST /subscriptions/ creates the row and, when next_expected_at is left out, projects it past today from first_seen_at. create_from_candidate instead walks from the last charge plus the cadence, and it also re-files the historical charges, which POST does not.
- `SubscriptionService.create_planned_from_candidate`: No endpoint. POST on the planned router creates a plan but does not link the detected transaction ids as history.
- `SubscriptionService.dismiss_candidate`: No endpoint. list_dismissed and undismiss exist in the service but neither this page nor the API exposes them.
- `SubscriptionService.upcoming_renewals`: No endpoint; the RenewalRow schema exists but no route returns it.
- `SubscriptionService.subscription_transactions_grouped`: No endpoint and no Pydantic schema: it returns the dataclasses SubscriptionCategoryGroup and SubscriptionMerchantRow, and the group total is computed by a separate helper.
- `SubscriptionService.mute_one_cycle`: No endpoint. PUT /subscriptions/{id} accepts status and muted_until, but the client would then have to compute the date itself.
- `SubscriptionService.count_refilable`: No endpoint for the dry run that says how many past charges would move.
- `SubscriptionService.refile`: No endpoint; PUT with a new category_id changes the subscription only, not its past charges.
- `CategoryService.ensure_subscriptions_root_and_children`: No endpoint, and the page relies on it at every load to seed the purpose children in the user's language and prune empty cadence children. It needs an explicit write or a server-side trigger, not a side effect of a GET.
- `CategoryService.list_subscription_children / get_subscriptions_root`: Only GET /categories/ exists, with is_subscriptions_root and nested children in the response. It is usable but returns the whole category list, because there is no filter for the subscriptions tree.
- `SubscriptionService.settle_due_cancellations`: No endpoint and GET /subscriptions/ does not settle first. The daily scheduler covers it, so between midnight and its next run a due cancellation could still be listed as active.

**Rules to move out of the view**

- Opening the page seeds or prunes the Subscriptions category tree in the UI language and settles due cancellations before it reads anything. (`src/kaleta/views/subscriptions/page.py:31` → SubscriptionService (one page or overview read), with the seeding moved to family creation or an explicit write)
- The detector window comes from a per-browser-user setting (0 means the service default of 730 days) and is reused for detection, the re-file count, the re-file and tracking. (`src/kaleta/views/subscriptions/page.py:26` → A server-side user preference read by SubscriptionService)
- Subscriptions split into current (active and muted) and cancelled; the renewals horizon is fixed at 30 days. (`src/kaleta/views/subscriptions/page.py:39` → Subscription overview response in schemas/subscription.py)
- When an edit changes the category to another non-empty one, save first, count matching past charges, and offer to re-file only if the count is above zero. (`src/kaleta/views/subscriptions/dialogs.py:220` → SubscriptionService.update, returning the refilable count in its response schema)
- The track dialog pre-selects the purpose suggested by the merchant map, and falls back to the first category in the list when nothing matches. (`src/kaleta/views/subscriptions/dialogs.py:333` → DetectorCandidate schema (suggested_category_id), filled by SubscriptionService.detect_candidates)
- Form defaults and parsing: cadence 30 when empty, whole days only, trimmed name, blank URL or notes to null. The rule already lives in the service module but not in a schema, so a raw API body skips the trimming. (`src/kaleta/views/subscriptions/dialogs.py:202` → SubscriptionCreate and SubscriptionUpdate validators)
- Cadence of 27-33 days counts as monthly and 350-380 as yearly, otherwise it is shown as a number of days. (`src/kaleta/views/subscriptions/helpers.py:21` → SubscriptionResponse and DetectorCandidate (a cadence kind field from core.cadence))
- Allowed actions by status: only active rows can be muted or cancelled, and only muted or cancelled rows can be reactivated. The service does not enforce this. (`src/kaleta/views/subscriptions/rows.py:119` → SubscriptionService guards, or allowed actions in SubscriptionResponse)
- The total of a category group is the sum of its merchants' charges. (`src/kaleta/views/subscriptions/rows.py:27` → A new response schema for the by-category groups)
- The cancellation date is required and defaults to today; a future date only schedules it. (`src/kaleta/views/subscriptions/dialogs.py:370` → SubscriptionService.cancel already defaults to today; keep the required check in the form)

**Live behaviour**

- No timers or push. Every write ends in a full page reload. The detector scans up to 730 days of transactions synchronously at each load, and an asyncio task tracks a candidate only in the fallback where no purpose categories exist.

**Browser state**

- subscriptions_detector_days: read; detector and re-file window in days, written by Settings > Features
- language: read; picks the language of the seeded purpose categories

**Watch out for**

- By reading the code (not run): editing through the dialog appears to clear payee_id. parse_subscription_form never sets it, and dialogs.py:227 passes the full model_dump to SubscriptionUpdate, so null counts as set. The re-file count then looks only at charges without a payee; the SPA must send only changed fields.
- KAL-WAC-002 promises a page focused on the subscription, but the view never reads the ?focus= parameter; the e2e test checks only the URL. The port must decide whether to implement it.
- Mute is described as one cycle, but no code in src/kaleta reads muted_until to end it, so a muted subscription stays muted until reactivated by hand.
- Loading the page writes to the database (category seeding and pruning, settlement). KAL-SUB-005, KAL-SUB-006 and KAL-CAT-011 are worded around opening this page, so moving the write changes what triggers them.
- The draft plan subscription-charge-matching adds a 'Check past charges' action to this page and changes matching; leave-nicegui says to do it now, so the port must include it.
- E2e tests select by NiceGUI and Quasar classes such as .nicegui-row and .q-card and need new selectors. The re-file, mute, reactivate, delete and dismiss flows have no e2e test in tests/e2e/test_subscriptions.py.

**Scenarios:** KAL-SUB-001, KAL-SUB-002, KAL-SUB-003, KAL-SUB-004, KAL-SUB-005, KAL-SUB-006, KAL-SUB-007, KAL-SUB-008, KAL-SUB-010, KAL-SUB-011, KAL-REC-001, KAL-REC-002, KAL-REC-003, KAL-UIX-014, KAL-WAC-002, KAL-CAT-011, KAL-NAV-004, KAL-NAV-005

**End-to-end tests:** `tests/e2e/test_subscriptions.py`, `tests/e2e/test_pointer_only_controls.py`, `tests/e2e/test_wizard_actions_widget.py`, `tests/e2e/test_categories.py`, `tests/e2e/test_navigation.py`

## `/wizard/safety-funds/{fund_id}` {#page-wizard-safety-funds-fund-id}

Plan and history of one irregular-expenses fund: balance, yearly items grouped by category at a tenth a month, suggestions from subscriptions and planned expenses, a monthly funding transfer, and payments. An unknown fund or a fund of another kind redirects to /wizard/safety-funds.

**Verdict:** port, size L. It is the only screen for an irregular fund's items, suggestions, funding and payments, and it is reached from the fund card's Items button. No other page duplicates it.

**View files**

- `src/kaleta/views/irregular_fund.py`

**Service calls**

- read: `AccountService.list`, `CategoryService.list`, `CategoryService.build_option_labels`, `IrregularItemService.plan`, `IrregularItemService.suggestions`, `IrregularItemService.history`, `IrregularItemService.monthly_contribution`
- write: `IrregularItemService.create`, `IrregularItemService.update`, `IrregularItemService.delete`, `IrregularItemService.accept`, `IrregularItemService.dismiss`, `IrregularItemService.record_payment`, `IrregularItemService.link_payment`, `IrregularItemService.create_funding_plan`

**API gaps**

- `IrregularItemService.history`: No route. reserve_funds.py has nothing that returns IrregularFundEntry rows (kind, signed amount, item link); the response also needs the limit or a has-more flag, which the view takes from HISTORY_LIMIT.
- `IrregularItemService.record_payment`: No route. The IrregularPaymentCreate schema exists but no endpoint uses it.
- `IrregularItemService.link_payment`: No route and no request schema to set or clear the item a transaction paid.
- `IrregularItemService.create_funding_plan`: No route. IrregularFundingCreate exists but is unused by the API, and POST /planned-transactions/ would bypass the service's match-and-refresh of the existing transfer (KAL-IRR-006).
- `IrregularItemService.monthly_contribution`: Only stored items, derived lines and suggestions carry monthly_contribution. The live preview of a typed amount has no endpoint, so the SPA repeats the tenth rule or needs a preview call.
- `CategoryService.build_option_labels`: GET /categories/?type=expense returns the categories with nested children but not the 'Root → Child' labels or their order; the SPA must build them.
- `KaletaError localisation (all writes)`: The error envelope in api/errors.py returns code and English message only, not message_key and params. The Polish toast of KAL-ERR-003 cannot be reproduced from the API.

**Rules to move out of the view**

- An item is 'due soon' when its month is this month or the next (months_until_due <= DUE_SOON_MONTHS), using the server's date. (`src/kaleta/views/irregular_fund.py:616` → IrregularItemResponse (a due_soon field filled by IrregularItemService.plan))
- The preview applies the yearly / 10 rule, rounded half up to the grosz, to an amount still being typed. (`src/kaleta/views/irregular_fund.py:173` → IrregularItemService / kaleta.core.irregular, exposed by an endpoint or one tested TypeScript copy)
- Accepting a suggestion sends only the fields that differ from it, so untouched values come from the live source. (`src/kaleta/views/irregular_fund.py:203` → IrregularItemService.accept (or a documented client rule for IrregularSuggestionOverrides))
- Only items with no source_subscription_id and no source_planned_id may be linked to a suggestion, and the suggestion's kind decides which field is set. (`src/kaleta/views/irregular_fund.py:423` → IrregularItemService (a link operation; the source-kind mapping is also at line 439))
- The funding proposal is available only with a backing account, at least one item or derived line, and another account to pay from. (`src/kaleta/views/irregular_fund.py:662` → IrregularFundPlan (a funding status field); create_funding_plan already enforces most of it)
- The funding transfer starts by default on the first day of next month, also when the typed date is invalid. (`src/kaleta/views/irregular_fund.py:69` → IrregularFundPlan or a default in IrregularFundingCreate)
- An unreadable payment date silently becomes today. (`src/kaleta/views/irregular_fund.py:323` → IrregularPaymentCreate (refuse it instead; the owner should confirm))
- Typed amounts are rounded to 0.01 and must be positive; the schemas refuse more than two decimals instead of rounding. (`src/kaleta/views/irregular_fund.py:79` → IrregularItemCreate / IrregularPaymentCreate)
- Choosing an item fills the payment's category from that item. The service already falls back to it when the category is empty. (`src/kaleta/views/irregular_fund.py:305` → IrregularItemService.record_payment (keep only the display default in the client))
- Derived line sources map to a label, a hint and the owning page ('gifts' to /wizard/gifts); an unknown source falls back to its raw name. (`src/kaleta/views/irregular_fund.py:56` → DerivedFundItem schema (a link and message keys))

**Live behaviour**

- none: no timers or background tasks. Every write rebuilds the refreshable body, which reloads the plan, suggestions and history over the websocket.

**Browser state**

- irregular_collapsed:{fund_id}: list of collapsed group keys, read and written, so groups stay collapsed after a reload (KAL-IRR-007)

**Watch out for**

- The API covers the plan, items and suggestions but none of the payments, history or funding, so about half of the page waits for spa-api-gaps.
- IrregularItemService.record_payment commits the transaction and then the item link in a second commit; a failure between them leaves an unplanned expense, which an HTTP retry could duplicate.
- create_funding_plan finds the existing transfer by its 'source → target' description, so renaming an account makes it plan a second transfer.
- Likely bug, from reading only: create_funding_plan creates the transfer without target_account_id and names the fund's account only in the description (`src/kaleta/services/irregular_item_service.py:656`). Posting such a transfer writes only the outgoing leg, so the fund's balance would never receive the monthly contribution. The salary plan does set the target. Fix this before exposing create_funding_plan in the API.
- The page loads for archived funds too, because IrregularItemService._fund does not check is_archived; decide whether the SPA keeps that.
- Item deletion has no confirmation dialog, unlike deletion on the funds page.

**Scenarios:** KAL-IRR-001, KAL-IRR-002, KAL-IRR-003, KAL-IRR-004, KAL-IRR-005, KAL-IRR-006, KAL-IRR-007, KAL-IRR-009, KAL-IRR-010, KAL-IRR-011, KAL-GFT-002, KAL-GFT-006, KAL-ERR-003

**End-to-end tests:** `tests/e2e/test_irregular_fund.py`, `tests/e2e/test_gifts.py`

## `/wizard/safety-funds` {#page-wizard-safety-funds}

Lists all reserve funds (emergency, irregular, savings goals) with progress, and creates, edits, archives and deletes them. Goals also take contributions and close with a release of money; ?show=goals filters and ?layout=reservoirs swaps bars for reservoirs.

**Verdict:** port, size L. It is the only screen that manages reserve funds and savings goals. The sidebar, wizard, dashboard actions, budget builder, radar and scenarios link to it.

**View files**

- `src/kaleta/views/safety_funds.py`
- `src/kaleta/views/components/reservoir.py`

**Service calls**

- read: `AccountService.list`, `ReserveFundService.list_with_progress`, `ReserveFundService.target_monthly_expense`, `ReserveFundService.target_from_monthly`, `ReserveFundService.last_contribution_source`
- write: `ReserveFundService.create`, `ReserveFundService.update`, `ReserveFundService.delete`, `ReserveFundService.archive`, `ReserveFundService.unarchive`, `ReserveFundService.contribute`, `ReserveFundService.close`

**API gaps**

- `ReserveFundService.list_with_progress`: GET /reserve-funds/ returns ReserveFundResponse without balance, progress, coverage or pace, and its target_amount is the last saved snapshot for a derived target. Only GET /reserve-funds/{id} has progress, so the list needs one call per fund.
- `ReserveFundService.list_with_progress (goals filter)`: GET /reserve-funds/ has include_archived but no kind filter for ?show=goals; the client can filter the full list.
- `ReserveFundService.target_monthly_expense`: No route returns the 12-month average monthly spend that the dialog's derived-target hint shows before saving.
- `ReserveFundService.last_contribution_source`: No route and no response field gives the account of the latest contribution, which the close dialog preselects (KAL-GOL-004).
- `KaletaError localisation (all writes)`: The error envelope in api/errors.py returns code and English message only, not message_key and params, so contribute and close errors cannot be shown in Polish.

**Rules to move out of the view**

- Survival months = balance / (target / multiplier), to 0.1, for an emergency fund with a multiplier and a positive target. Otherwise the card shows months_of_coverage, which uses 90-day spending. (`src/kaleta/views/safety_funds.py:735` → ReserveFundService.with_progress / ReserveFundWithProgress (a survival_months field))
- Goal state from the pace: zero means reached, no whole month left means due now, otherwise a monthly pace. (`src/kaleta/views/safety_funds.py:791` → ReserveFundWithProgress (a goal status field))
- Progress status thresholds: 100% good, 50% warning, below that bad. (`src/kaleta/views/safety_funds.py:79` → ReserveFundWithProgress (a status field), if other screens need the same bands)
- Reservoir level: unavailable without a target or a live backing account, then empty, partial, full or overflow, with the same rounding as the bar. (`src/kaleta/views/components/reservoir.py:69` → ReserveFundWithProgress (a level state), or one tested TypeScript helper)
- The derived target preview is multiplier x 12-month average monthly spend, and it locks the target field. (`src/kaleta/views/safety_funds.py:214` → ReserveFundService.target_from_monthly, through a target preview endpoint)
- Multiplier and derived target are sent only for an emergency fund, target date only for a goal; the schema refuses only a target date on another kind. (`src/kaleta/views/safety_funds.py:301` → ReserveFundBase validator)
- Defaults for a new fund: a multiplier of 3, and a blank name replaced by the kind's default name. (`src/kaleta/views/safety_funds.py:296` → ReserveFundCreate / ReserveFundService.create for the multiplier; the name can stay a client translation)
- The closing dialog releases to the last contribution's account if it is another existing account, otherwise it keeps the money in place. (`src/kaleta/views/safety_funds.py:530` → ReserveFundService (a suggested release account on the goal))
- Contributions and releases may use any account except the fund's own. Currency is not filtered, so the service refuses a mismatch only on save. (`src/kaleta/views/safety_funds.py:471` → ReserveFundService (eligible accounts, including the same currency))
- Contributions and closings are dated today and get a translated description built in the view. (`src/kaleta/views/safety_funds.py:494` → GoalContribution / GoalClose defaults (date) in ReserveFundService)

**Live behaviour**

- none: no timers or background tasks. Every write reloads the page; the reservoir layout adds a visibilitychange script that pauses its CSS animation in a hidden tab.

**Browser state**

- None.

**Watch out for**

- wizard_action_service.py:120 links to /wizard/safety-funds?focus={id}, but the page takes only show and layout, so focus does nothing today; decide whether the SPA implements it.
- Create, update, archive and delete do not catch KaletaError (safety_funds.py:342), so a service refusal has no field or toast handling in this view to copy.
- The dialog always uses an account. Editing an envelope-backed fund sends backing_account_id without backing_mode, which the update validation refuses.
- list_with_progress runs twice per load and issues balance and spending queries per fund; a list endpoint should avoid repeating that.
- show and layout live in the URL, not in storage; the SPA must keep these query parameters because tests and links use them.

**Scenarios:** KAL-FND-001, KAL-FND-002, KAL-FND-004, KAL-GOL-001, KAL-GOL-002, KAL-GOL-003, KAL-GOL-004, KAL-RSV-001, KAL-RSV-002, KAL-RSV-003, KAL-RSV-004, KAL-NAV-004, KAL-NAV-005

**End-to-end tests:** `tests/e2e/test_reserve_funds.py`, `tests/e2e/test_savings_goals.py`, `tests/e2e/test_irregular_fund.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_unplanned_radar.py`

## `/wizard` {#page-wizard}

Financial Wizard hub: one dismissible mentor suggestion, four setup done-cards (institution, account, categories, import), and an index of 14 routines linking to the wizard sub-pages.

**Verdict:** port, size M. Pinned in the navigation, specified by artboard 3d, and the only in-app link found to several sub-pages such as /wizard/pay-yourself. No other page duplicates it.

**View files**

- `src/kaleta/views/wizard.py`

**Service calls**

- read: `InstitutionService.list`, `AccountService.list`, `CategoryService.list`, `TransactionService.count`, `WizardMentorService.suggestions`, `MemberNameService.names`, `MemberNameService.is_household`

**API gaps**

- `WizardMentorService.suggestions`: No route and no Pydantic schema; MentorSuggestion is a dataclass carrying i18n keys, params and a cta_url.
- `MemberNameService.names / is_household`: No route exposes members or a household flag; api/v1/auth.py has only GET /auth/mfa.
- `InstitutionService.list / AccountService.list / CategoryService.list`: List routes exist but return full rows (accounts with balances, categories with nested children) when the page needs only counts. A single setup-status response would replace three lists.
- `TransactionService.count`: No count route. GET /transactions/ gives the total only alongside a page of rows, so page_size=1 is a workaround.
- `app.storage.user wizard_mentor_dismissed / wizard_onboarding_open`: No API stores these per-user preferences. The dashboard action widget and the Settings Features tab use the same state.

**Rules to move out of the view**

- Setup step completion: at least one institution, one account, one transaction, and categories of both the expense and the income type; all four mean setup is done. (`src/kaleta/views/wizard.py:212` → New setup-status method and schema (for example on WizardMentorService))
- Expense and income category counts are derived in the view from the flat category list. (`src/kaleta/views/wizard.py:185` → Same setup-status response, or CategoryService)
- Mentor suggestions show only once all four setup steps are done; the first one not dismissed wins. (`src/kaleta/views/wizard.py:258` → WizardMentorService.suggestions, given stored dismissals)
- Setup section starts open until setup is complete, unless the user has chosen otherwise. (`src/kaleta/views/wizard.py:313` → Setup-status response plus a user preference)
- Catalogue of routines and their routes, with routines that have a page ordered first. It is static, so it may stay a frontend constant. (`src/kaleta/views/wizard.py:115` → SPA route table; no service needed)

**Live behaviour**

- none

**Browser state**

- wizard_mentor_dismissed: read and written; list of dismissed suggestion keys, also read by dashboard_widgets/wizard_actions.py and reset by settings/features_tab.py
- wizard_onboarding_open: read and written; whether the Setup section is expanded, also set to True by settings/features_tab.py

**Watch out for**

- The hero eyebrow counts all suggestions, including dismissed ones (wizard.py:244), so it can say one is waiting while the card says all quiet. Decide whether to keep or fix this.
- Dismissals are shared by three screens, so the storage must move for all of them together or be bridged while NiceGUI and the SPA coexist.
- All 14 routines now have a route, so the 'not built' row and footnote branches are currently dead code.
- KAL-SET-001 to 012 (all @manual) describe a separate step-by-step Setup page with budget assignment that this hub does not implement, though test_setup_wizard.py names that feature. The spa-screens-planning rule to automate manual scenarios needs an owner decision here.
- The restyle fidelity check for artboard 3d must pass on the ported page, and mentor cta_url values must match SPA routes.

**Scenarios:** KAL-ONB-001, KAL-ONB-002, KAL-HHS-018, KAL-UIX-015, KAL-UIX-002, KAL-RDY-001, KAL-NAV-001, KAL-NAV-004, KAL-NAV-012

**End-to-end tests:** `tests/e2e/test_setup_wizard.py`, `tests/e2e/test_household.py`, `tests/e2e/test_pointer_only_controls.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_pay_yourself_salary.py`

## `/wizard/monthly-readiness` {#page-wizard-monthly-readiness}

Four-stage checklist for the current month: close last month, confirm income, copy budgets forward, acknowledge upcoming bills. Each stage can be marked done or undone.

**Verdict:** port, size S. In the sidebar, and the target of the monthly-readiness notification and the plan-next-month action item. No other page has the four-stage checklist; only the budget copy overlaps with a budgets endpoint.

**View files**

- `src/kaleta/views/monthly_readiness.py`

**Service calls**

- read: `MonthlyReadinessService.stage_1`, `MonthlyReadinessService.stage_2`, `MonthlyReadinessService.stage_3`, `MonthlyReadinessService.stage_4`, `MemberNameService.names`, `MemberNameService.is_household`
- write: `MonthlyReadinessService.get_or_create`, `MonthlyReadinessService.mark_stage`, `MonthlyReadinessService.apply_stage_3`, `MonthlyReadinessService.set_seen`

**API gaps**

- `MonthlyReadinessService.get_or_create`: No route. MonthlyReadinessResponse exists but is unused by the API, and it inserts a row when the month has none, so a plain GET would write.
- `MonthlyReadinessService.stage_1 / stage_2 / stage_3 / stage_4`: No routes; the page needs one combined response. new_count, skipped_count and all_seen are plain @property values, which Pydantic does not serialise. MonthlyReadinessResponse does serialise ready_at, which mark_stage sets when all four stages are done, and the client can count the four stage flags.
- `MonthlyReadinessService.mark_stage`: No route to mark a stage done or undone.
- `MonthlyReadinessService.apply_stage_3`: POST /budgets/copy-forward performs the same copy, but the client must work out the previous month and nothing marks stage 3 done.
- `MonthlyReadinessService.set_seen`: No route to acknowledge a planned bill for a month.
- `MemberNameService.names / is_household`: No route exposes members or a household flag.

**Rules to move out of the view**

- Copying budgets forward and marking stage 3 done are two calls in two sessions; if the second fails, the budgets are copied but the stage stays open. (`src/kaleta/views/monthly_readiness.py:212` → MonthlyReadinessService.apply_stage_3, as one transaction)
- Copy is offered only when there are new rows and the stage is not done. (`src/kaleta/views/monthly_readiness.py:210` → Serialised new_count on Stage3AllocateNewMonth)
- The month worked on is always the server's current month. (`src/kaleta/views/monthly_readiness.py:42` → MonthlyReadinessService default month)
- Income counts as received when actual is at least expected. (`src/kaleta/views/monthly_readiness.py:177` → Stage2IncomeRow, as a serialised flag)

**Live behaviour**

- none

**Browser state**

- None.

**Watch out for**

- All seven KAL-RDY scenarios are @manual and e2e only checks the sidebar route, so behaviour must be automated before porting.
- The month-end action item and notification prompt planning the next month, but the page always opens the current month and has no month picker.
- Stage 2 'actual' is total income split by expected share (a v1 approximation in the service), so per-line figures are not real matches, and amounts carry no currency.
- Bills are listed per occurrence but acknowledged per planned_id, so a weekly bill's checkboxes share one state and disagree until reload.
- Month names come from Python's calendar module rather than the translations, and 'Review transactions' opens the ledger without any filter.

**Scenarios:** KAL-RDY-001, KAL-RDY-002, KAL-RDY-003, KAL-RDY-004, KAL-RDY-005, KAL-RDY-006, KAL-RDY-007, KAL-NAV-004, KAL-NAV-005

**End-to-end tests:** `tests/e2e/test_navigation.py`

## `/wizard/pay-yourself` {#page-wizard-pay-yourself}

Proposes a safe fixed monthly salary from recent irregular income, replays the resulting buffer in a chart, and creates the monthly transfer between two accounts.

**Verdict:** port, size M. Reachable from the wizard hub's salary row, and no other page calculates a salary or buffer. The plan it creates is an ordinary planned transaction, but the proposal is unique to this page.

**View files**

- `src/kaleta/views/wizard_salary.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `SalaryService.propose`, `AccountService.list`
- write: `SalaryService.create_salary_plan`

**API gaps**

- `SalaryService.propose`: No route for window, basis and override. SalaryProposal exists, but final_buffer, is_multi_currency and the month label are plain @property values that Pydantic does not serialise.
- `SalaryService.create_salary_plan`: No route. POST /planned-transactions/ can create a transfer with target_account_id, but the client would have to repeat the monthly frequency, the 'source → target' description and the differing-accounts check.
- `MIN_HISTORY_MONTHS (salary_service constant)`: The empty state shows the minimum number of months, which no schema or endpoint exposes.

**Rules to move out of the view**

- The transfer starts by default on the first day of next month. (`src/kaleta/views/wizard_salary.py:42` → SalaryService, as a suggested start date in SalaryProposal)
- Allowed look-back windows are 6, 12 and 24 months, default 12; the default duplicates DEFAULT_WINDOW_MONTHS and the service accepts any window of one month or more. (`src/kaleta/views/wizard_salary.py:35` → schemas/salary.py and SalaryService)
- Changing the window or the basis discards the manual salary override. (`src/kaleta/views/wizard_salary.py:153` → SPA form state; document it in the propose endpoint)
- Creating the transfer needs at least two accounts; the first two in the list are the default source and target. (`src/kaleta/views/wizard_salary.py:251` → SalaryService, as eligibility in the proposal)
- The plan uses the last calculated salary, not an edited amount that has not been applied. (`src/kaleta/views/wizard_salary.py:295` → SalaryPlanCreate carries the amount; the SPA must make the applied amount explicit)
- The minimum history shown in the empty state comes from a service constant imported by the view. (`src/kaleta/views/wizard_salary.py:169` → SalaryProposal, as a required-months field)

**Live behaviour**

- none

**Browser state**

- dark_mode: read once at page load to choose the chart colours

**Watch out for**

- Not in the sidebar: the hub is the only in-app link found, so the hub and this page must keep matching routes.
- The e2e file only checks rendering and the link from the hub; override, basis change and plan creation are covered by integration tests of the service, not through the UI.
- After creation the form stays active and nothing prevents a second click from creating a duplicate monthly transfer.
- A worst month of 0.00 gives a zero salary, which SalaryPlanCreate rejects (amount must be above 0), so the user sees only a generic invalid-plan message.
- Income in several currencies is summed without conversion; the page only warns about it.
- The chart sends amounts as floats, while the API rule is amounts as strings, so the SPA must convert for the chart only.

**Scenarios:** KAL-SAL-001, KAL-SAL-002, KAL-SAL-003, KAL-SAL-004, KAL-SAL-005, KAL-SAL-006, KAL-ERR-004

**End-to-end tests:** `tests/e2e/test_pay_yourself_salary.py`

## `/wizard/scenarios` {#page-wizard-scenarios}

What-if panel: the user lays income changes, one-off amounts and recurring amounts over an account's balance forecast. It shows a verdict (monthly cashflow, balance at horizon, runway, first negative day) and a baseline-versus-projected chart.

**Verdict:** port, size M. It is linked from the wizard index (views/wizard.py:95) and has seven BDD scenarios of its own. It shares the chart with /forecast, but the delta builder and the verdict exist nowhere else.

**View files**

- `src/kaleta/views/wizard_scenarios.py`
- `src/kaleta/views/components/forecast_chart.py`
- `src/kaleta/views/chart_utils.py`

**Service calls**

- read: `ForecastService.available_accounts`, `ForecastService.forecast_account`, `ScenarioService.simulate`, `scenario_service.horizon_days (module function)`, `forecast_service.point_shifted_by (module function, via forecast_chart)`

**API gaps**

- `ScenarioService.simulate`: No route in src/kaleta/api/v1/ exposes scenarios. It needs a POST taking account_id, a horizon in months and a list of ScenarioDelta, and returning the baseline points, projected points, verdict and pins in one response.
- `ScenarioService.simulate (response schema)`: ScenarioSimulation, ForecastResult and ScenarioShift are dataclasses with float money and have no Pydantic response. ScenarioVerdict is a schema, but goes_negative is a plain property and would not be serialised.
- `ForecastService.forecast_account`: GET /api/v1/forecast/balance covers the plain baseline (account_id optional, horizon_days up to 720, insufficient_data). It takes days, not months, and cannot take deltas, so it does not replace the simulation endpoint.

**Rules to move out of the view**

- The horizon defaults to 12 months. The service already clamps it to 1-24 months and converts it to days (30 a month), so the view's own clamp is a duplicate. The API accepts only days and publishes no month limit. (`src/kaleta/views/wizard_scenarios.py:276` → new scenario simulation request schema with the default and the limit, using scenario_service.horizon_days)
- The view builds the baseline first and passes the same account_id to both services, so that a percentage income change is read against the right account's income. (`src/kaleta/views/wizard_scenarios.py:175` → ScenarioService (one method that takes account_id, months and deltas))
- Amounts accept a comma, spaces and non-breaking spaces, and an unreadable amount gets a translated message. The ScenarioDelta schema already refuses NaN and infinity. (`src/kaleta/views/wizard_scenarios.py:85` → a shared SPA amount parser)
- An income cut below -100% is refused with a translated sentence. The schema enforces the limit, but only with an English ValueError. (`src/kaleta/views/wizard_scenarios.py:227` → ScenarioDelta schema limit, with an error code or message key the SPA can translate)
- A blank label falls back to a default label for the delta kind. The schema accepts an empty label. (`src/kaleta/views/wizard_scenarios.py:234` → ScenarioDelta schema or the simulation request (optional label))
- Only monthly, quarterly and yearly cadences are offered; the schema and the service also accept once, daily, weekly and biweekly. (`src/kaleta/views/wizard_scenarios.py:66` → ScenarioDelta schema, if the owner wants the limit enforced)
- The verdict sentence has three outcomes: newly negative, already negative in the baseline, or stays positive. (`src/kaleta/views/wizard_scenarios.py:333` → ScenarioVerdict schema (a serialised outcome field))
- A scenario pin is placed on the chart only when the projected series has a point on that exact date, through point_shifted_by. (`src/kaleta/views/components/forecast_chart.py:93` → ScenarioService response (pins carrying their point value))

**Live behaviour**

- No timers. Every change of account, horizon or delta re-runs the forecast and the simulation; a cache miss runs Prophet or the naive forecaster in a thread pool. The first simulation runs after the page body is built, with a "running" label shown until it ends.

**Browser state**

- dark_mode: read, to colour the chart

**Watch out for**

- The forecast chart is shared with /forecast, so both ports need the same chart component to avoid two different pictures.
- The delta list lives only in server memory for the page's life (KAL-WIF-006). The SPA must hold it in component state and must not persist it.
- Quick successive changes can start overlapping slow forecasts; the SPA must ignore stale responses.
- The page has its own notify_error because of a NiceGUI slot problem. It shows the English exc.message, so service errors are not translated here.

**Scenarios:** KAL-WIF-001, KAL-WIF-002, KAL-WIF-003, KAL-WIF-004, KAL-WIF-005, KAL-WIF-006, KAL-WIF-007

**End-to-end tests:** `tests/e2e/test_wizard_scenarios.py`

## `/wizard/unplanned-radar` {#page-wizard-unplanned-radar}

Lists irregular expenses that repeat every few months to about a year, with a yearly total and a suggested monthly saving. Each candidate can be turned into a planned transaction or dismissed, and plans that already carry linked earlier charges are listed below.

**Verdict:** port, size M. It is linked from the wizard index (views/wizard.py:96) and has its own detector and BDD scenarios. The subscriptions detector covers monthly charges and the radar deliberately excludes them, so the two do not duplicate each other.

**View files**

- `src/kaleta/views/wizard_unplanned_radar.py`
- `src/kaleta/views/error_handling.py`

**Service calls**

- read: `UnplannedRadarService.detect`, `UnplannedRadarService.planned_with_history`, `AccountService.list`, `CategoryService.list`, `CategoryService.build_option_labels`
- write: `UnplannedRadarService.dismiss`, `UnplannedRadarService.create_planned_from_candidate`

**API gaps**

- `UnplannedRadarService.detect`: No radar route exists. A GET should return the candidates with the RadarSummary totals; RadarCandidate and RadarSummary are already Pydantic schemas.
- `UnplannedRadarService.planned_with_history`: No route. GET /api/v1/planned-transactions/ returns plans without linked_count or linked_dates, so the section cannot be built from it.
- `UnplannedRadarService.dismiss`: No route. The method takes a whole RadarCandidate, which has no id, so the API needs a source identity (payee_id, or source_name when there is no payee) and should find the candidate again on the server.
- `UnplannedRadarService.create_planned_from_candidate`: No route. POST /api/v1/planned-transactions/ creates a plan but cannot link the historical charges, and without the link a renamed plan would leave the candidate on the radar.
- `CategoryService.build_option_labels`: GET /api/v1/categories/ has the type=expense filter the page needs, but returns no "Parent → Child" label. The SPA can build it from parent_id.

**Rules to move out of the view**

- The summary (count, yearly total, monthly set-aside) is derived in the view by calling RadarSummary.from_candidates. The arithmetic is in the schema, but no service returns it with the list. (`src/kaleta/views/wizard_unplanned_radar.py:75` → UnplannedRadarService (return candidates and summary together))
- Only expense categories are offered for the plan. create_planned_from_candidate does not check the category's type itself. (`src/kaleta/views/wizard_unplanned_radar.py:78` → UnplannedRadarService.create_planned_from_candidate)
- Pre-fill: name, typical amount, next expected date, last charge's account and dominant category come from the candidate; an account or category that is no longer available is left empty. (`src/kaleta/views/wizard_unplanned_radar.py:289` → UnplannedRadarService candidate response)
- The amount is quantised to 0.01, and an empty start date falls back to the candidate's next expected date. The service repeats both. (`src/kaleta/views/wizard_unplanned_radar.py:316` → new request schema for converting a candidate)
- Planning is refused when the family has no account. (`src/kaleta/views/wizard_unplanned_radar.py:290` → SPA empty state; the service already checks the account reference)

**Live behaviour**

- none

**Browser state**

- None.

**Watch out for**

- Clearing the account or category in the dialog has no effect: the view sends None and the service falls back to the candidate's value (unplanned_radar_service.py:299-300). The API should tell "not sent" from "cleared".
- Conversion is not atomic: PlannedTransactionService.create commits before link_history runs, so a failure in between leaves a plan without its history.
- If the API accepts a candidate from the client, the client controls transaction_ids, frequency and payee_id. Re-detecting on the server avoids that.
- The planned section also lists plans whose charges were linked by hand or by the subscriptions detector, so it must not be labelled as radar conversions only.

**Scenarios:** KAL-REC-003, KAL-REC-005, KAL-REC-006, KAL-REC-007, KAL-REC-008, KAL-REC-009, KAL-IRR-008, KAL-ERR-010

**End-to-end tests:** `tests/e2e/test_unplanned_radar.py`

## `/wizard/annual-review` {#page-wizard-annual-review}

A three-step yearly review for a chosen year (?year=): plan against actual per expense category, carrying budgets into the next year with a percentage per category, and keeping, adjusting or dropping each subscription and irregular-fund item.

**Verdict:** port, size M. It is linked from the wizard index (views/wizard.py:84) and has its own service and BDD scenarios. It writes through the same yearly plan as the budget builder, but the year-end summary, percentage carry and commitments list are not on another inventoried page here.

**View files**

- `src/kaleta/views/annual_review.py`
- `src/kaleta/views/error_handling.py`

**Service calls**

- read: `AnnualReviewService.summary`, `AnnualReviewService.carry`, `AnnualReviewService.commitments`, `YearlyPlanService.diff`
- write: `YearlyPlanService.apply`, `AnnualReviewService.adjust`, `AnnualReviewService.drop`

**API gaps**

- `AnnualReviewService.summary`: No route. GET /api/v1/budgets/summary takes a date range, but there is no annual-review endpoint returning AnnualSummary; the row's difference is a plain property and would not be serialised.
- `AnnualReviewService.carry`: No route. It needs the year and a map of category id to percentage, and returns AnnualCarry with the next year's payload and replaces_plan.
- `YearlyPlanService.diff`: No yearly-plan router exists, so the preview of added, updated and unchanged budget cells is unavailable.
- `YearlyPlanService.apply`: No route. POST bulk upsert in budgets.py can write Budget rows but not the YearlyPlan row, so it cannot replace this write.
- `AnnualReviewService.commitments`: No route for the merged list. Subscriptions and fund items can be read separately, but the client would have to repeat the merge, the yearly cost and the linked-item exclusion.
- `AnnualReviewService.adjust`: PUT /api/v1/subscriptions/{sub_id} changes the charge but does not call sync_from_subscription, so the linked fund item would keep the old amount. PUT on a fund item needs a fund_id, which Commitment does not carry.
- `AnnualReviewService.drop`: POST /api/v1/subscriptions/{sub_id}/cancel covers subscriptions. Deleting a fund item through reserve_funds.py needs a fund_id that Commitment lacks.

**Rules to move out of the view**

- The year must lie between the current year minus 5 and the current year; anything else silently becomes the current year. The service has no such limit. (`src/kaleta/views/annual_review.py:49` → annual-review request validation (router or AnnualReviewService))
- A percentage is quantised to 0.01 and one below -100 is raised to -100. The service refuses such a value instead of clamping it. (`src/kaleta/views/annual_review.py:188` → carry request schema (ge=-100, 2 decimal places))
- Carry is a multi-step write: build the payload, diff it, stop when nothing is added or updated, confirm, then apply the payload held by the page. (`src/kaleta/views/annual_review.py:212` → AnnualReviewService (preview and apply that take year and adjustments, not a payload))
- The total difference is computed in the view as planned total minus actual total. (`src/kaleta/views/annual_review.py:119` → AnnualSummary schema (serialised difference on rows and total))
- An adjusted amount must be a number above zero. (`src/kaleta/views/annual_review.py:314` → new request schema for adjusting a commitment (gt=0))

**Live behaviour**

- No timers or background work. Each section is redrawn on its own after a change; a percentage is applied on blur or Enter, not on each keystroke.

**Browser state**

- None.

**Watch out for**

- "Keep" only shows a label and saves nothing, so it is lost on any refresh of the section. The owner should confirm this is intended before the port copies it.
- "Drop" acts at once, with no confirmation: it cancels a subscription or deletes a fund item.
- Applying replaces an existing plan for the next year. YearlyPlanService.apply commits the plan row before the budget rows, so a failure between them leaves the two out of step.
- The diff lists only cells the new plan derives; budget rows of the next year that the plan does not cover stay untouched and are not shown.
- The payload is held in page memory between preview and apply, so a budget change made in between is not picked up.

**Scenarios:** KAL-ANR-001, KAL-ANR-002, KAL-ANR-003, KAL-IRR-011, KAL-ERR-010

**End-to-end tests:** `tests/e2e/test_annual_review.py`

## `/wizard/gifts` {#page-wizard-gifts}

Yearly gift plan as an editable grid of people by occasions, with row, column and year totals. People and occasions can be added, renamed, moved and removed; cells take a note, can be linked to the expense that paid for them, and an empty year can be copied from the previous one.

**Verdict:** port, size L. It is reachable from the sidebar (layout.py:100) and from the irregular fund's derived Gifts line, and no other page edits this data. The view has 537 lines (M), moved up one step for the inline-edit grid.

**View files**

- `src/kaleta/views/gifts.py`

**Service calls**

- read: `GiftService.grid`, `GiftService.buyable_transactions`, `GiftService.removable_total`
- write: `GiftService.ensure_default_occasions`, `GiftService.set_cell`, `GiftService.link_transaction`, `GiftService.mark_not_bought`, `GiftService.add_person`, `GiftService.add_occasion`, `GiftService.rename_person`, `GiftService.rename_occasion`, `GiftService.move_person`, `GiftService.move_occasion`, `GiftService.archive_person`, `GiftService.archive_occasion`, `GiftService.copy_year`

**API gaps**

- `GiftService.grid`: There is no gifts router in api/v1. A GET of one year's grid is needed; the GiftGrid schema already exists and carries all totals.
- `GiftService.ensure_default_occasions`: No endpoint. The page runs this write while loading, with names translated by the view, so the API needs an explicit initialise call or server-side localised defaults instead of a GET that writes.
- `GiftService.set_cell`: No endpoint. The page also needs the recalculated totals after each save, so the write should return the new GiftGrid or at least the cell plus totals.
- `GiftService.buyable_transactions`: No endpoint. GET /transactions/ can filter by type expense but has no filter for 'not linked to a gift', and TransactionResponse has no gift_id. The service returns ORM Transaction rows, so a picker schema is needed (LoanLinkCandidate is a similar one).
- `GiftService.link_transaction`: No endpoint to mark a cell as bought by linking an expense.
- `GiftService.mark_not_bought`: No endpoint to unlink every expense from a cell.
- `GiftService.add_person / GiftService.add_occasion`: No create endpoints; GiftName and GiftLaneResponse can serve as the schemas.
- `GiftService.rename_person / GiftService.rename_occasion`: No rename endpoints.
- `GiftService.move_person / GiftService.move_occasion`: No reorder endpoints; the service takes a step of -1 or +1.
- `GiftService.removable_total`: No endpoint for the amount that the removal dialog must show before confirmation (KAL-GFT-006).
- `GiftService.archive_person / GiftService.archive_occasion`: No endpoints; they need an optional from_year so that the write matches the year named in the dialog.
- `GiftService.copy_year`: No endpoint; the page needs the number of copied cells back.

**Rules to move out of the view**

- The default occasions and their order (birthday, name day, Christmas, Easter, St Nicholas, other), created in the user's language on the first visit. (`src/kaleta/views/gifts.py:39` → GiftService (ensure_default_occasions with a locale))
- Saving an amount must send the cell's existing note again, because set_cell overwrites the note with whatever the payload holds. The note dialog must likewise resend the amount. (`src/kaleta/views/gifts.py:269` → GiftService.set_cell with a partial-update schema (unset fields stay unchanged))
- An amount is rounded to 0.01 before validation, a blank means delete the cell, and an unchanged amount is not written. (`src/kaleta/views/gifts.py:60` → GiftCellSet schema (rounding) and GiftService.set_cell (no-op))
- A note or a bought mark is only allowed on a cell that already has an amount. (`src/kaleta/views/gifts.py:297` → GiftService / GiftCellResponse (cell-id based note endpoint enforces it))
- Copying is offered only when the shown year has no cells and the previous year has some, and the source is always year - 1. The service checks for an empty target and source on its own. (`src/kaleta/views/gifts.py:107` → GiftGrid (a can_copy_previous field))
- The removal dialog names the current calendar year and must show the total for that same year. The archive methods already default to the current year, but removable_total needs the year from the caller. (`src/kaleta/views/gifts.py:467` → GiftService.removable_total with the same default, and a removal preview that returns from_year and total)

**Live behaviour**

- No timers or background tasks. Each cell change saves over the websocket and updates the total labels in place without redrawing, so Tab continues to the next cell; every other write reloads the page.

**Browser state**

- None.

**Watch out for**

- Saving on every value change can send overlapping requests for one cell; the SPA needs debounce or save on blur, and must drop stale responses so that totals stay right.
- Emptying an amount deletes the cell with its note and unlinks its expenses, with no confirmation; the port must keep or deliberately change this.
- The bought picker offers only the 50 newest unlinked expenses, so an older purchase cannot be linked; an API version should add search.
- The e2e tests depend on data-testid values built from ids (gift-cell-, gift-row-total-, gift-col-total-, gift-bought-), so the Vue screen should keep them.

**Scenarios:** KAL-GFT-001, KAL-GFT-002, KAL-GFT-003, KAL-GFT-004, KAL-GFT-005, KAL-GFT-006, KAL-GFT-007

**End-to-end tests:** `tests/e2e/test_gifts.py`

## `/wizard/personal-loans` {#page-wizard-personal-loans}

Tracks money lent to and borrowed from people: header totals, outstanding and settled loans, and their repayments. Dialogs add, edit and delete a loan and record a repayment, optionally linked to a ledger transaction or mirrored as a new one.

**Verdict:** port, size M. It is reachable from the sidebar (layout.py:101), the wizard, the net worth footnote and loan notifications, and it is the only page that edits loans. The view has 692 lines with standard dialogs, and the API already covers almost everything.

**View files**

- `src/kaleta/views/personal_loans/__init__.py`
- `src/kaleta/views/personal_loans/page.py`
- `src/kaleta/views/personal_loans/dialogs.py`
- `src/kaleta/views/personal_loans/rows.py`
- `src/kaleta/views/personal_loans/helpers.py`

**Service calls**

- read: `PersonalLoanService.list_loans`, `PersonalLoanService.list_counterparties`, `PersonalLoanService.totals`, `PersonalLoanService.list_link_candidates`, `AccountService.list`, `CategoryService.list`, `CategoryService.build_option_labels`, `personal_loan_service.parse_loan_form (module function)`, `personal_loan_service.parse_repayment_form (module function)`, `personal_loan_service.compute_remaining (module function)`
- write: `PersonalLoanService.upsert_counterparty`, `PersonalLoanService.create_loan`, `PersonalLoanService.update_loan`, `PersonalLoanService.delete_loan`, `PersonalLoanService.record_repayment`, `PersonalLoanService.delete_repayment`
- The API already returns `remaining` in PersonalLoanWithRepayments, so the client does not need compute_remaining.

**API gaps**

- `PersonalLoanService.upsert_counterparty`: No get-or-create by name. POST /personal-loans/counterparties returns 409 for an existing name and the loan body accepts only counterparty_id, so a client must look up, create and then save; a counterparty_name on the loan write would make it one request.
- `PersonalLoanService.list_link_candidates`: GET /personal-loans/link-candidates has only limit, not include_ids. The edit dialog therefore cannot get the label of the loan's current linked transaction, which the endpoint leaves out as already linked.
- `CategoryService.build_option_labels`: GET /categories/ returns categories with children but no 'Parent → Child' label, so the client must build it. This is a shared picker concern, not specific to this page.

**Rules to move out of the view**

- Saving a loan is a multi-step write: find or create the counterparty by name, then create or update the loan. The counterparty is committed first, so a refused loan leaves it behind. (`src/kaleta/views/personal_loans/dialogs.py:265` → PersonalLoanService (one save with a counterparty name) and PersonalLoanCreate/Update)
- Loan form normalisation: trimmed non-empty counterparty, upper-case currency cut to 3 letters with PLN as default, blank opening date means today, blank notes become null. It lives in parse_loan_form, which the API does not use. (`src/kaleta/views/personal_loans/dialogs.py:251` → PersonalLoanCreate / PersonalLoanUpdate / CounterpartyCreate validators)
- Repayment form normalisation: blank date means today, account 0 means no mirror, blank note becomes null. It lives in parse_repayment_form; the link-or-mirror exclusion is already enforced by record_repayment. (`src/kaleta/views/personal_loans/dialogs.py:337` → RepaymentCreate validators)
- Picking a linked transaction fills the principal with its amount only when the principal is still empty or zero. (`src/kaleta/views/personal_loans/dialogs.py:118` → Stays in the client; LoanLinkCandidate.amount already supplies the value)

**Live behaviour**

- none

**Browser state**

- None.

**Watch out for**

- wizard_action_service.py:162 links to /wizard/personal-loans?focus=<id>, but the page takes no focus parameter, so the link opens the page without highlighting the loan. The port should honour it or drop it.
- PersonalLoanService.totals adds remaining amounts across currencies, although each loan has its own currency, and the header shows the sum without a currency.
- Form errors from parse_loan_form and parse_repayment_form are untranslated English strings shown as toasts; the port needs translated messages.
- The repayment dialog offers income and expense categories together, and record_repayment checks only that the category exists, so a mirrored transaction can get a category of the wrong type.
- The view deletes a repayment on one click with no confirmation, and the loan list has no paging in the view or the API.

**Scenarios:** KAL-DBT-001, KAL-DBT-002, KAL-DBT-003, KAL-DBT-004, KAL-DBT-005, KAL-NTF-002, KAL-NAV-004, KAL-NAV-005

**End-to-end tests:** `tests/e2e/test_debt_tracking.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_notifications.py`, `tests/e2e/test_wizard_actions_widget.py`

## Overlaps {#overlaps}

- /budget-plan and /budgets: the same panel is counted in both rows. Merge them into one /budgets row; the old address is only a redirect.
- Splitting a yearly total into months: the Plan tab writes 12 equal rounded months (1000.00 becomes 999.96, budget_service.py:127), while Budget Builder and Annual Review spread the rounding remainder over the last three months so the sum is exact (yearly_plan_service.py:28-49). Use the second rule everywhere.
- Yearly cost of a subscription: Annual Review uses amount x 365 / cadence for every cadence (annual_review_service.py:195), the Subscriptions panel uses monthly x 12 (subscription_service.py:970), and the irregular fund uses yearly_amount(), which counts a 350-380 day cadence as one charge (subscription_service.py:1161). A 50.00 charge every 30 days reads 608.33 in Annual Review and 600.00 in the panel.
- A what-if dated before the first forecast point: /wizard/scenarios moves it to the first point (scenario_service.py:139), while /forecast ignores it because apply_scenarios matches exact dates (forecast_service.py:138-164). Both pages lay one-off amounts over the same chart, so share one rule and one chart component, and consider merging the what-if parts.
- Monthly transfer between own accounts: the salary plan stores target_account_id and posts both legs (salary_service.py:269); the irregular fund's funding plan stores none, so posting writes only the outgoing leg (irregular_item_service.py:656).
- Months an emergency fund covers: the Safety Funds card divides the balance by target / multiplier (safety_funds.py:735), while the API's months_of_coverage, the dashboard figure and the scenario runway use 90-day average spending (reserve_fund_service.py:463 and :494). One fund can show two different numbers.
- Copying last month's budgets: the Plan toolbar, Monthly Readiness stage 3 and POST /budgets/copy-forward do the same copy, and the previous-month rule is written twice (toolbar.py:93, monthly_readiness_service.py:30).
- Writing budgets: the /budgets title dialog, the Plan grid, Budget Builder and Annual Review all write the same Budget rows. The title dialog adds nothing the Plan tab lacks and is a candidate to drop.
- Creating a plan: quick add on /payment-calendar is a smaller copy of the /planned form. It lacks the target account for transfers, the category-by-type filter and the KaletaError handling that /planned has. Reuse one form component.
- Posting due items: /planned, /payment-calendar and the shell's auto_post.py each repeat the 'stored days or 30' window (planned_transactions.py:351, payment_calendar.py:464, auto_post.py:44).
- Detected charge to planned transaction: Subscriptions and the unplanned radar each create a plan and then link the past charges with the same non-atomic steps. One 'plan from candidate' endpoint could serve both.
- Default start on the first day of next month is written twice (irregular_fund.py:69, wizard_salary.py:42).
- Transfer currency check: goal contributions and releases refuse accounts in different currencies (reserve_fund_service.py:357), but the salary plan and the irregular funding plan do not check it.
- The ?focus= links to Subscriptions, Safety Funds and Personal Loans (wizard_action_service.py:84, :120, :162) are ignored by all three pages. Decide this once for the three ports.
