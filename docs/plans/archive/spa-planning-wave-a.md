---
plan_id: spa-planning-wave-a
title: Port the planning screens, wave A (budgets, plans, calendar, forecast)
area: frontend
effort: large
status: archived
archived_at: 2026-12-28
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the planning screens, wave A

Parent: [spa-screens-planning](../spa-screens-planning.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/planning.md`.

## Intent

The planning group has 17 screens. It goes out in two pull requests so that
each stays reviewable: this wave takes the screens about money already
planned, and wave B takes the financial wizard and its pages. Each screen
moves to the Vue SPA over `/api/v1`, its rules move to services, its NiceGUI
view is deleted, and its end-to-end tests are ported.

## Screens and lanes

One agent per lane, each in its own worktree with its own PostgreSQL.

- **A1 budgets**: `/budgets` with its three tabs (Overview, Realization,
  Plan) and the add/edit dialog. Artboards `2b` (Realization) and `2c` (Plan).
  The owner merged `/budget-plan` into `/budgets` (2026-12-23):
  `/budget-plan` stays a redirect to `/budgets?tab=plan` for one release, and
  the Plan tab is the annual grid of `views/budget_plan/`. API gaps (annual
  grid, clear one category's year, cell lookup and clear) are closed here.
- **A2 budget builder**: `/wizard/budget-builder`.
- **A3 planned**: `/planned`.
- **A4 payment calendar**: `/payment-calendar`. Artboard `3c`. Its
  calculations leave the view for a service first (the inventory names
  `payment_calendar_page` as one of the largest functions).
- **A5 forecast**: `/forecast`. Artboard `3a`. Its calculations leave the view
  for a service first; a forecast can take seconds, and the screen stays
  usable meanwhile.

The fidelity harness already knows these screens' SPA side
(`spa-fidelity-artboards`, #577). The contracts its prepare hooks rely on are
part of the screens' scope: a tab named exactly `Realization` and one named
exactly `Plan` on `/budgets`; `[data-day$="-14"]`, then
`.k-day-panel .k-day-item` on `/payment-calendar`; the source folders
`web/src/screens/budgets`, `payment-calendar` and `forecast`.

## Scope

- In: the screens above; the API they need, with integration tests; their
  rules moved into services; their views deleted; their e2e tests ported;
  their `@manual` scenarios automated where the page does what they say.
- Not in scope: new features, a new look beyond the artboards, the screens of
  wave B, the `/reports/budget-variance` merge (the owner kept it separate).

## Acceptance criteria

- `test ! -e src/kaleta/views/budgets`
- `test ! -e src/kaleta/views/budget_plan`
- `test ! -e src/kaleta/views/payment_calendar.py`
- `test ! -e src/kaleta/views/planned_transactions.py`
- `test ! -e src/kaleta/views/forecast.py`
- `uv run python scripts/restyle_fidelity.py check 2b`
- `uv run python scripts/restyle_fidelity.py check 2c`
- `uv run python scripts/restyle_fidelity.py check 3a`
- `uv run python scripts/restyle_fidelity.py check 3c`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the screens on the trial app and accepts their look and behaviour.

## BDD

The scenarios of these screens keep their ids and meaning. Where the inventory
found a scenario that says something the page never did, the scenario is
corrected to the page's behaviour (default below) and the change is listed in
the Implementation notes:

- KAL-BUD-011: a negative amount is clamped to 0, and 0 clears the budget.
- KAL-PLN-004: there is no occurrences count; the end date bounds a plan.
- KAL-PLN-005 and 006: the list shows neither the end date nor the target
  account. Default: add both columns to the SPA list, since the scenarios ask
  for them and the data is in the response.

## Open questions

- KAL-PLN-005/006 columns: add them (default) or correct the scenarios.

## Implementation notes

(filled in as work progresses; each lane writes under its own heading)

### Lane A2 notes

- API: `/api/v1/yearly-plans` with `GET /builder` (plan, pulled rows with their
  monthly and yearly figure and cadence in the member's language, section totals,
  the default category of a new variable line), `POST /totals` (reads amounts only),
  `POST /diff` (adds `outcome`: `changes`, `nothing_to_change`, `empty_plan`) and
  `POST /apply`. Rules moved to `BudgetBuilderService` and `YearlyPlanService`.
- Stricter requests: names collapsed, not blank, at most 100 characters; amounts
  `MoneyAmount` and 0 or more; at most 200 lines a section; category ids within int32,
  existing (404) and for expenses (422), refused at the line's field
  (`variable_lines.0.category_id`). The old page kept a name left blank and turned an
  empty amount into 0; both are refused at the field now.
- `ErrorDetails._field_at` gives a refusal inside a list its path
  (`income_lines.0.name`); before, it had no field and became a toast.
- Apply is one transaction (it committed the plan before the budget rows), and it
  keeps the stored reserve lines, which the old page dropped.
- Differences on purpose: totals follow typed amounts (the old page refreshed them
  only on add or remove); the diff lists every row (the old one cut each group at 30
  without saying so); pulled rows are no longer at 75% opacity (axe: contrast); on a
  phone a line wraps (name and delete, then amount and category) instead of squeezing
  four fields into 390 px; "View budgets" uses the darker accent text.
- Not changed: edits only to income lines or fixed lines without a category still
  cannot be saved, since Apply stops when no budget row changes; removing a line does
  not clear budget rows written earlier.

### Lane A5 notes

- **The answer is composed on the server.** `compose_forecast` and
  `ForecastService.forecast_view` do what the view did (preset, then what-ifs; the
  reference line from the raw forecast with the same what-ifs; figures, the first 14
  days, the pins and the default what-if date read off the result). `POST
  /api/v1/forecast/view` serves it and stores nothing; a what-if or a preset asks again,
  and the forecaster cache answers it without a model run, so the skeleton never shows
  (KAL-FCT-013). Points gain `spread` (upper minus lower) so that the chart stacks its
  band without arithmetic in TypeScript; the view gains `today` for the chart's marker.
- **`ForecastUnavailableError` is raised now**, by `forecast_view` only, when the model
  gives no answer on a history long enough to forecast (`ForecastResult.model_failed`).
  Before, a Prophet failure read "Insufficient transaction history". The page
  shows the refusal in place of the chart (503 `forecast_unavailable`).
- **What-ifs stay in session storage**, under the keys the NiceGUI page wrote
  (`forecast_account`, `_horizon`, `_preset`, `_scenarios`), so they survive the cutover
  and the privacy position is unchanged. `GET/PUT /forecast/settings` and `POST
  /forecast/scenarios` (cookie sessions only, like `/session/new-transaction`). A stored
  what-if passes the request schema or is left out on its own; the old float amounts read.
- **Stricter than the page:** a what-if label is not blank, has its spaces collapsed and
  at most 100 characters; at most 50 what-ifs; the amount is `MoneyAmount`. The old form
  refused a blank label too, with a toast; now the refusal is at the field.
- **Chart library: ECharts 6.1.0** (`web/src/components/EChart.vue`, `charts.ts`), the one
  the NiceGUI pages draw with, registered piecewise. The tooltip is drawn on the canvas
  (`renderMode: 'richText'`), as the SPA's policy allows no style attribute. About
  178 kB gzipped, loaded only with the screen.
- **Differences from the old page:** the four figures wrap two by two below about 900px
  and the two tables stack below 768px (the old page overflowed by 67px on a phone); the
  two tables end on one line (fidelity row 13); the title row sits 16px higher, as the
  SPA's title has line-height 1. Kept as they were: figures with a dot decimal, and
  no Baseline key without a preset. (The change figure was in ink then, `.k-stat-figure`
  setting its colour after `.k-amount--*`; the coordinator's theme fix 46b0efd3 colours
  it since, and 3a's report has the row as a match. The " zł" went in the second
  fidelity round.)
- **The staleness rule** (`stale_action`) is now the `stale` computed of the screen, with
  a component test; its unit tests went with the view. KAL-FCT-012 stays `@planned`: it
  needs the Prophet extra and the owner's pass. KAL-FCT-004/005/006/008 and
  KAL-PLN-013/014 describe controls the page does not have, so they stay `@manual`.
- `views/components/forecast_chart.py` and `chart_utils.py` stay for `/wizard/scenarios`.

### Lane A3 notes

- `/planned` is on the SPA (`web/src/screens/planned/`); the NiceGUI view and its
  payee combobox (`views/components/payee_field.py`) are deleted.
- API: `GET /planned-transactions/` answers `PlannedTransactionListItem` (the old
  fields plus account, target account, category and payee names, `signed_amount`
  and `next_occurrence`), in a fixed number of queries whatever the length of the list
  (the plans, then one each for accounts, categories, payees and the accounts transfers
  arrive on: at most five). New
  routes: `GET /price-drifts`, `POST /{id}/post-due?lookback_days=` (1 to 180) and
  `POST /{id}/accept-price`. The session answers `payment_calendar_overdue_days`
  (the Settings value, 0 or nothing means 30, at most 180), which the screen sends
  as `lookback_days`; `/payment-calendar` can use the same field.
- Stricter requests, with refusals at their field: a name is required; the amount
  is rounded to the grosz and must stay above zero; the step is 1 to 366 (a much larger
  yearly step would carry a date past year 9999); the end date may not come before the
  start; the category must be of the plan's type and a transfer has none; a create
  checks the target account as an update did; an id of 0 is "Choose one". All but
  the step limit and the end date were rules of the old form.
- `payee_name` on create and update: a typed payee is matched or made in the plan's
  own transaction, so a refused plan leaves no payee. `post_due` posts through
  `post_occurrences`: all due occurrences or none (it used to commit one by one,
  also for the calendar's "post all" and the auto-post).
- BDD: KAL-PLN-004 corrected to the page (no occurrences count; an end date bounds
  the plan) and automated; KAL-PLN-005/006 got the end-date and target-account
  columns (plan default) and KAL-PLN-006 is automated.
- Differences from the old page: the start and end dates are date fields, not two
  open calendars; the category field is hidden for a transfer instead of empty;
  "Calendar view" takes the accent text colour (the primary one failed contrast);
  on a phone the row buttons stay in sight. Amounts keep the old `+7,200.00`.

### Lane A4 notes

- API: `/api/v1/payment-calendar` with `GET /month`, `POST /post`, `POST /post-due`,
  `GET /occurrences/{planned_id}/{occurrence_date}/link-candidates` and
  `POST /occurrences/{planned_id}/{occurrence_date}/link`. Skip, undo skip and
  quick add use the routes of `/planned-transactions`. The view's rules (day marks,
  "late only before today", the sign of an amount, the stored window) are in
  `PaymentCalendarService`, with unit and integration tests.
- Stricter requests: a new plan's name is stripped and must not be blank
  (`planned.name_required`, at `name`), as the old quick add refused it itself.
  Posting refuses a date after today (`errors.planned_transaction.not_due`) and a date
  that is not an occurrence of its plan, and posts all of a list or none of it.
  "Post all due" is one savepoint now; the old page committed one occurrence at a time.
- The session answer carries `payment_calendar_overdue_days` (the stored value, 30 when
  it is missing or zero; at most 366 in this lane, 180 since the merge, see the
  coordinator notes). Settings, still NiceGUI, writes it; PATCH does
  not take it.
- Kept as the old page did it: the month's totals leave subscription charges out; the
  overdue list looks back from the 1st of the month shown, so an item late since earlier
  this month is not in the strip; the quick add offers every category and no target
  account for a transfer.
- Changed on purpose: below 768px the panel goes under the grid and the cells drop
  their figure and "Today" mark (the old page was 90px wider than a phone). "Today" also
  picks today. As `3c` draws them, the month's In and Out figures are green and red (the
  theme's order made them ink), the picked day has a 1.5px edge and a bolder number,
  the cells are 102px high and the panel 448px wide (open rows 6, 7 and 9 of
  `fidelity/3c.md`).
- Gone with the view: `overdue_age_label`, which the page never drew, and its tests.

### Lane A1 notes

- Scenarios: KAL-BUD-011 now reads "a negative amount is taken as 0; 0
  removes the month's budget" (the brief's default; the old page crashed on
  0). KAL-BUD-008/009 name the page's year selector, which replaced the old
  plan toolbar's own year field. BUD-003/004/008/009/011 are `@automated`
  (`tests/e2e/test_budget_plan_editing.py`, `test_budget_plan.py`).
- The yearly split is `split_yearly_total`: each month gets the total / 12
  rounded half up, and the cents left over go to Dec, Nov, Oct, ... so the
  twelve months sum exactly (the old split lost or added cents). A total
  whose first month would be 0 is refused at the field.
- Clear-all on a plan row asks first (ConfirmDialog); the old page cleared at
  once. The yearly dialog's live per-month preview is replaced by a static
  hint and a toast with the month amount.
- Charts: `echarts` 6.1.0 (the version NiceGUI bundles), tree-shaken, loaded
  with the Overview tab. Tooltips use `renderMode: 'richText'` because the
  CSP forbids inline styles; colours come from the theme's CSS variables
  and redraw when dark mode changes.
- The plan years the user added are kept in BudgetsScreen, not PlanTab: the
  tab panel mounts lazily and lost them on the first switch.
- `/budget-plan` is a 302 to `/budgets?tab=plan` (`MOVED_PATHS` in
  `spa.py`). Shell and navigation e2e tests that used /budgets as "a NiceGUI
  page" now use /reports.
- Removing `kaleta.views.budgets` exposed an import cycle
  (error_handling -> settings.user_prefs -> settings page -> error_handling);
  error_handling now imports the events preference inside the handler.

### Coordinator notes

- **Merging the five lanes.** Lanes A3 and A4 both read the member's overdue
  window and both refused a blank plan name. One rule each was kept:
  `overdue_window_days` in `planned_transaction_service` (default 30, at most
  180, the most Settings lets a member set), which `PaymentCalendarService` and
  the session answer use, with `PostDueRequest` bounded to 180 too; and A3's
  `errors.planned_transaction.name_required` ("Give the plan a name."), so the
  calendar's quick add now says what `/planned` says. Lanes A1 and A5 both brought
  ECharts 6.1.0; the budget chart now goes through A5's `components/EChart.vue`
  and `charts.ts`, the SPA's one chart set-up. The number-field floor of
  `test_number_fields_round.py` is the count left after the five pages: 28.
- **The independent review** found one important defect: a yearly total under
  about 0.21 split into months of 0.00 or -0.01 (0.06, 0.18), which `PUT
  /budgets/plan/yearly-total` wrote and the Budget Builder's apply turned into a
  500. `split_yearly_total` now falls back to rounding the twelfth down when the
  usual split leaves a month at zero or below, the Builder uses it instead of its
  own copy, and the plan refuses a total under 0.12 by checking every month (new
  KAL-BUD-023, unit test over every total from 0.01 to 30.00). Its smaller findings
  went to `chores.md`.
- **Navigation test.** After the merge the drawer reaches `/payment-calendar` from
  another SPA page, so the test looked for a heading named after the page inside
  `main`. The calendar titles itself with the month, as `3c` draws it; for that
  page the test reads the name in the top bar.
- **Fidelity.** `2b`, `2c`, `3a`, `3c` (and `2a`, which shares the shell) took
  eight critic rounds. What the rows changed beyond the five screens, all toward
  the artboards, which every screen shares:
  - the header row is 61px (60 and the rule under it) with its contents centred,
    not 7px down as NiceGUI set it;
  - the rail is 65px in the SPA and in `views/layout.py` (the artboards draw 64px
    of rail with the rule outside it); its rules have 7px margins and the first
    tile starts 14px down; the wordmark's tracking is -.01em;
  - a stat figure's tone colours it (`.k-stat-figure.k-amount--*`), and page
    eyebrows sit on a normal line;
  - the year chip that is on has no outline.
  Rows that stay different give their reason where the element is drawn: the
  Used card's decimal and the Total row's whole (KAL-BUD-017, reworded with its
  numbers), the month and year pickers on the Plan tab (KAL-BUD-020), the forecast's
  presets only with Prophet (KAL-FCT-009) and the KPI period following the horizon,
  the hyphen minus of `money.ts`, the 2a selection bar and `/tags` link (archived
  plans).
- **Scenarios changed by the lanes:** KAL-FCT-010 (no Run button: every change
  reruns; with Prophet see KAL-FCT-012), KAL-BUD-017 (above), KAL-PLN-004 to 006 as
  the plan's defaults; new KAL-PLN-039 and 040 (the calendar's sublines and "Post
  this day") and KAL-BUD-023.
- **Asked of the owner:** subscription charges are a grey ("flat") dot on the
  calendar because a charge cannot be posted from it, while the cell's net counts
  it as money out. Whether they should be red like other spending is the owner's
  call; the server rule (`DayMarks`) is unchanged until then.
- **The forecast's history ends today, for every caller.** Fidelity 3a row 19 showed
  the actual line running past the Today marker: `forecast_account` took every
  transaction as history, those dated ahead too (the seed fills the whole month).
  Lane A5's second round (c332cd16) ends the history today at today's balance, carries
  a quiet today forward, and lets a row dated ahead move the forecast from its own day,
  as a planned one does. That is `forecast_account` itself, so the dashboard, the
  wizard and `GET /forecast/balance` forecast the same way now; the lane's first note
  that they were unchanged held only for `ForecastUnavailableError`. New KAL-FCT-014,
  covered by `test_a_row_dated_ahead_moves_the_forecast_not_the_history`. The
  all-accounts name the service writes is now "All accounts".
- **Two more changes outside the five screens**, both from fidelity or the gate:
  the ledger's account cell (`/transactions`, artboard 2a row 11) has no right
  padding, so a name keeps the whole 150px track the artboard gives it, the
  description's own inset keeping the two apart; and `tests/e2e/ledger.py`'s
  `pick_open_menu_option` gives a still virtual list about two seconds before it
  calls it the bottom (it gave up after three looks 40 ms apart, and two tests of
  the suite failed so under `-n 4` in this branch's verify runs; the chore is
  ticked). Waiting longer did not cure the transaction form: a later gate run
  failed the same way on 'mBank'. `TransactionForm.choose` now types the option's
  name into the select, so Quasar's own search moves to it and draws it, as the
  categories test does; the 20 e2e files that use the ledger helpers pass.
- **A failed forecast model is a refusal of its own** (KAL-FCT-015, new): the page
  says the model gave no answer, where the NiceGUI page called it a short history.
  The Budget Builder's stored reserve lines go back on Apply (KAL-BBD-007); a vitest
  of `request(edited(…))` now fails if they are dropped.
- **Assertions taken out of existing tests**, each replaced, not loosened:
  `test_budget_builder_apply.py` drove the NiceGUI page; lane A2 moved its one test,
  apply once after reopening the diff, into `test_budget_builder.py`
  (`test_confirm_applies_the_plan_once_after_reopening_the_diff`) against the SPA,
  with the same one-apply and one-January-row checks;
  `test_forecast.py` asserted the NiceGUI chart's DOM and the Run button on every
  install, now the SPA chart's and KAL-FCT-010's rule that the button shows only with
  Prophet; `test_planned_transactions.py` moved its list checks to
  `test_planned_page.py` with the same literals (lane A3); `test_api_forecast.py`
  compared the old all-accounts label "All Accounts", now "All accounts".
- **Owner trial (2026-12-26).** The owner tried the five screens on the trial
  app and accepted their look and behaviour ("ładnie i szybko działa"): the
  manual criterion. The subscription dot question stays open; until the owner
  answers, charges keep the grey dot.

## Implementation

Landed on 2026-12-28 (PR #582).

| SHA | Author | Date | Message |
|---|---|---|---|
| `b2017126` | Dawid Adamski | 2026-12-28 | Merge pull request #582 from DawidAdamski/plan/spa-planning-wave-a |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/design/restyle/fidelity/2a.md
- docs/design/restyle/fidelity/2b.md
- docs/design/restyle/fidelity/2c.md
- docs/design/restyle/fidelity/3a.md
- docs/design/restyle/fidelity/3c.md
- docs/harness/runs/spa-planning-wave-a.jsonl
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-planning-wave-a.md
- src/kaleta/api/errors.py
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/budgets.py
- src/kaleta/api/v1/forecast.py
- src/kaleta/api/v1/payment_calendar.py
- src/kaleta/api/v1/planned.py
- src/kaleta/api/v1/yearly_plans.py
- src/kaleta/auth/budget_month.py
- src/kaleta/auth/forecast_preferences.py
- src/kaleta/auth/session.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/budget.py
- src/kaleta/schemas/forecast.py
- src/kaleta/schemas/payment_calendar.py
- src/kaleta/schemas/planned_transaction.py
- src/kaleta/schemas/wizard_projections.py
- src/kaleta/schemas/yearly_plan.py
- src/kaleta/services/budget_builder_service.py
- src/kaleta/services/budget_service.py
- src/kaleta/services/forecast_service.py
- src/kaleta/services/payment_calendar_service.py
- src/kaleta/services/planned_transaction_service.py
- src/kaleta/services/wizard_projection_service.py
- src/kaleta/services/yearly_plan_service.py
- src/kaleta/spa.py
- src/kaleta/views/__init__.py
- src/kaleta/views/budget_builder.py
- src/kaleta/views/budget_plan/__init__.py
- src/kaleta/views/budget_plan/constants.py
- src/kaleta/views/budget_plan/dialogs.py
- src/kaleta/views/budget_plan/grid.py
- src/kaleta/views/budget_plan/helpers.py
- src/kaleta/views/budget_plan/panel.py
- src/kaleta/views/budget_plan/toolbar.py
- src/kaleta/views/budgets/__init__.py
- src/kaleta/views/budgets/chart.py
- src/kaleta/views/budgets/constants.py
- src/kaleta/views/budgets/dialogs.py
- src/kaleta/views/budgets/helpers.py
- src/kaleta/views/budgets/overview.py
- src/kaleta/views/budgets/page.py
- src/kaleta/views/budgets/realization.py
- src/kaleta/views/components/forecast_chart.py
- src/kaleta/views/components/payee_field.py
- src/kaleta/views/error_handling.py
- src/kaleta/views/forecast.py
- src/kaleta/views/layout.py
- src/kaleta/views/payment_calendar.py
- src/kaleta/views/planned_transactions.py
- src/kaleta/views/settings/user_prefs.py
- src/kaleta/views/theme.py
- tests/e2e/budgets_page.py
- tests/e2e/ledger.py
- tests/e2e/planned_page.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_budget_builder.py
- tests/e2e/test_budget_builder_apply.py
- tests/e2e/test_budget_comparisons.py
- tests/e2e/test_budget_plan.py
- tests/e2e/test_budget_plan_editing.py
- tests/e2e/test_budget_realization.py
- tests/e2e/test_budgets_unified.py
- tests/e2e/test_dashboard_desktop.py
- tests/e2e/test_dialog_enter.py
- tests/e2e/test_forecast.py
- tests/e2e/test_navigation.py
- tests/e2e/test_payment_calendar_accuracy.py
- tests/e2e/test_planned_category_by_type.py
- tests/e2e/test_planned_page.py
- tests/e2e/test_planned_payee_target.py
- tests/e2e/test_planned_transactions.py
- tests/e2e/test_spa_shell.py
- tests/e2e/test_transactions.py
- tests/integration/test_api_forecast.py
- tests/integration/test_api_planned.py
- tests/integration/test_budgets_page_api.py
- tests/integration/test_forecast_settings.py
- tests/integration/test_payment_calendar_api.py
- tests/integration/test_planned_screen_api.py
- tests/integration/test_session_writes.py
- tests/integration/test_yearly_plans_api.py
- tests/unit/services/test_budget_service.py
- tests/unit/services/test_forecast_service.py
- tests/unit/services/test_forecast_view.py
- tests/unit/services/test_payment_calendar_service.py
- tests/unit/views/test_budget_plan_cells.py
- tests/unit/views/test_budgets_tabs.py
- tests/unit/views/test_forecast_chart.py
- tests/unit/views/test_number_fields_round.py
- tests/unit/views/test_payment_calendar_cells.py
- tests/unit/views/test_realization_note.py
- tests/unit/views/test_theme.py
- tests/unit/views/test_user_prefs.py
- web/package-lock.json
- web/package.json
- web/src/components/EChart.vue
- web/src/components/charts.ts
- web/src/components/fieldErrors.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/generated/theme.css
- web/src/screens.ts
- web/src/screens/budgets/BudgetChart.vue
- web/src/screens/budgets/BudgetsScreen.vue
- web/src/screens/budgets/MonthBudgetsDialog.vue
- web/src/screens/budgets/OverviewTab.vue
- web/src/screens/budgets/PlanCellDialog.vue
- web/src/screens/budgets/PlanGrid.vue
- web/src/screens/budgets/PlanRow.vue
- web/src/screens/budgets/PlanTab.vue
- web/src/screens/budgets/PlanYearDialog.vue
- web/src/screens/budgets/PlanYears.vue
- web/src/screens/budgets/PrevDecember.vue
- web/src/screens/budgets/RealizationRow.vue
- web/src/screens/budgets/RealizationTab.vue
- web/src/screens/budgets/TabControls.vue
- web/src/screens/budgets/budgetText.ts
- web/src/screens/forecast/ForecastScreen.vue
- web/src/screens/forecast/ScenarioForm.vue
- web/src/screens/forecast/forecastChart.ts
- web/src/screens/forecast/forecastText.ts
- web/src/screens/payment-calendar/CalendarCell.vue
- web/src/screens/payment-calendar/DayPanel.vue
- web/src/screens/payment-calendar/LinkDialog.vue
- web/src/screens/payment-calendar/OccurrenceItem.vue
- web/src/screens/payment-calendar/OccurrenceMenu.vue
- web/src/screens/payment-calendar/OverdueStrip.vue
- web/src/screens/payment-calendar/PaymentCalendarScreen.vue
- web/src/screens/payment-calendar/QuickAddDialog.vue
- web/src/screens/payment-calendar/calendarText.ts
- web/src/screens/planned/PlannedForm.vue
- web/src/screens/planned/PlannedRow.vue
- web/src/screens/planned/PlannedScreen.vue
- web/src/screens/planned/PriceDrifts.vue
- web/src/screens/planned/plannedText.ts
- web/src/screens/transactions/LedgerFilters.vue
- web/src/screens/transactions/LedgerRow.vue
- web/src/screens/transactions/PlannedDialog.vue
- web/src/screens/transactions/SelectionBar.vue
- web/src/screens/transactions/TransactionsScreen.vue
- web/src/screens/wizard/budget-builder/BudgetBuilderScreen.vue
- web/src/screens/wizard/budget-builder/DiffDialog.vue
- web/src/screens/wizard/budget-builder/PlanLine.vue
- web/src/screens/wizard/budget-builder/PlanSection.vue
- web/src/screens/wizard/budget-builder/PulledRows.vue
- web/src/screens/wizard/budget-builder/links.ts
- web/src/screens/wizard/budget-builder/plan.ts
- web/src/shell/NavDrawer.vue
- web/src/shell/shell.css
- web/tests/budgetBuilder.test.ts
- web/tests/budgets.test.ts
- web/tests/forecast.test.ts
- web/tests/paymentCalendar.test.ts
- web/tests/planned.test.ts
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA. Still @planned in docs/bdd.md: KAL-FCT-012 — retag before or after archiving.
