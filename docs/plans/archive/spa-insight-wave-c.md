---
plan_id: spa-insight-wave-c
title: Port the insight screens, wave C (the dashboard)
area: frontend
effort: large
status: archived
archived_at: 2026-12-30
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the insight screens, wave C (the dashboard)

Parent: [spa-screens-insight](../spa-screens-insight.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/insight.md#page-dashboard`.

## Intent

The dashboard (`/`) moves to the Vue SPA over `/api/v1`: the desktop grid of
artboards `1c` (light) and `1d` (dark), the phone bands of artboard `1f`, the
Customize dialog, and the 15 selectable widgets. Its rules move into services, its
NiceGUI view and widget package are deleted, and its end-to-end tests are ported.

The owner decided on 2026-12-29:

- A member's dashboard layout moves from NiceGUI's `app.storage.user` to a database
  table, and the layouts saved today are carried over, so nobody loses theirs.
- The mentor suggestions a member dismissed move to the same table, and the API
  filters them out (the dashboard's "Needs attention" and the wizard hub).
- The draft plan `dashboard-first-load-speed` is folded in: every widget loads on
  its own, so a slow one no longer holds up the ones after it.

## Screens and lanes

One agent per lane, each in its own worktree with its own PostgreSQL, at most three
lane databases at once beside `kaleta-testpg`. The lanes share only the generated
client, `screens.ts`, `PORTED_PATHS`, the widget map `web/src/screens/dashboard/widgets.ts`,
i18n files and `docs/bdd.md`.

The widget contract is fixed here, so that the three lanes start together: a widget
is a component `web/src/screens/dashboard/widgets/<WidgetId>.vue` with the props
`cols` and `rows` and no other input; it loads its own data, shows its own loading
and error state, and is entered in `widgets.ts` under its widget id. W1 owns the
grid, the bands and the map; W2 and W3 add their entries.

- **W1 layout and shell**: a `member_preference` table (one row per member and
  key, JSON value) with its migration; a `DashboardLayoutService` holding the rules
  the inventory lists under "Rules to move out of the view" (validation, resolution
  on read, the legacy KPI merge, both resets, at least one widget, the phone hero);
  the widget catalogue served with the layout; `GET/PUT /api/v1/dashboard/layout`
  and `POST /api/v1/dashboard/layout/reset` (`widgets` or `layout`); the carry-over
  of saved layouts and dismissals (below); `WizardPreferences` reads and writes the
  table; the Vue page: grid (drag, resize, Alt+Arrow), phone bands, Customize.
  Artboards `1c`, `1d`, `1f`.
- **W2 money widgets**: `balance_card`, `month_card`, `safe_to_spend`,
  `cashflow_chart`, `savings_rate_trend`, `net_worth_trend`, `ytd_summary`,
  `credit_utilization`, with the API they lack (total balance and its 30-day
  change, the account breakdown, the savings rate with its six-month mean and the
  target, the emergency cover in months, the 30-day prediction). Net worth history
  and the credit cards exist since wave B.
- **W3 activity widgets**: `wizard_actions`, `budget_variance_month`,
  `top_merchants`, `upcoming_planned` (with posting an occurrence),
  `largest_transactions`, `recent_transactions`, `quick_actions`, with the API they
  lack (action items, the largest transactions, recent transactions with names and
  a signed amount, occurrences across plans and posting one, the variance's
  severity and overspend).

W1 merges first; W2 and W3 rebase on it. Until then they mount their widgets on a
test page of their own.

## Carrying layouts over

NiceGUI keeps `app.storage.user` as one file per browser under
`~/.kaleta/nicegui/`, each holding the session's member id and schema beside
`dashboard_layout`, `dashboard_widgets` and `wizard_mentor_dismissed`. At startup,
once, the app reads those files and writes what it finds into `member_preference`
for that member, unless the member already has a row for the key. When one member
has several files, the newest file wins for the layout, and the dismissals are
joined. A file without a member, or with a member who is gone, is skipped. The
files are not changed or deleted (their removal belongs to `nicegui-removal`).

## Scope

- In: the page, the widgets and the Customize dialog above; the API they need, with
  integration tests; the rules moved into services and schemas; the preference
  table, its migration and the carry-over; the view and `views/dashboard_widgets/`
  deleted; their e2e tests ported, and characterisation e2e tests first where the
  inventory found none.
- The seven legacy KPI widgets are not drawn: a stored layout that has them is
  merged into the cards on read, as today (KAL-DSH-004).
- Folded in: `dashboard-first-load-speed`. Each widget asks for its own data, so
  the page draws as soon as the layout is known; the 30-day prediction is computed
  in a thread pool as today and cached per family for the day.
- Not in scope: the report builder (wave D); a setting for the savings-rate target
  (it stays 20 percent, returned by the API); moving other preferences (language,
  dark mode, the start day of a month) to the table, which the settings port does;
  deleting the NiceGUI storage files.

## Acceptance criteria

- `test ! -e src/kaleta/views/dashboard.py`
- `test ! -e src/kaleta/views/dashboard_widgets`
- `test ! -e docs/plans/dashboard-first-load-speed.md`
- `uv run python scripts/restyle_fidelity.py check 1f`
- 1c and 1d moved to [spa-fidelity-dashboard-shell](../spa-fidelity-dashboard-shell.md) by
  the owner on 2026-12-30 (see Coordinator notes).
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the dashboard on the trial app, on a wide window and a
  phone, and accepts its look and behaviour.

## BDD

KAL-DSH-001 to 012 and 015 keep their ids and meaning. New: the layout follows the
member to another browser; a layout saved before the port is still there after it;
a dismissed suggestion stays dismissed on another browser; a slow widget does not
hold up the others; posting a due occurrence from the dashboard. Each is tagged
`@automated` when its test passes.

## Open questions

- Drag and resize: NiceGUI used SortableJS. Default: no new dependency; pointer
  events and the keyboard (Alt+Arrow) in a small composable, as the grid needs only
  moves within one list and a size from a fixed set.
- Where the table lives: Default: in the family schema, keyed by the member's user
  id, so a family's data stays in one schema and its export and deletion take it
  along.
- Amounts: Default: the member's currency from `GET /session`, through `money.ts`,
  as waves A and B did.
- The top-merchants window leaves today out, `/reports/top-merchants` keeps it.
  Default: one window in `ReportService`, the widget's (30 days up to yesterday),
  with the endpoint's default unchanged and the window passed explicitly.
- A planned transfer shows as money out. Default: the API returns a direction, and
  a transfer shows without a sign.
- Dismissing a suggestion on the dashboard: Default: the same call as the wizard
  hub, so both pages agree.
- Chart animations: the owner missed the drawing animations (wave B). Default: not
  here; the chore inbox holds it.

## Implementation notes

(each lane writes under its own heading)

### Lane W1 notes

- Table: `member_preferences` (plural, as every family table), in the family's
  schema, `user_id` → `users.id` with `ON DELETE CASCADE`, `key` (64), JSON
  `value`, unique on both. Revision `b0c1c0d4432f`. Left out of the audit log
  (a drag writes it; it is no change to the ledger); in the backup round trip.
- Widget ids in requests are an enum (`DashboardWidgetId`, legacy ids too):
  an unknown id is refused with 422, where the NiceGUI route dropped it.
  Sizes are 1..4, a list at most 32 entries; a size a widget may not take,
  or none, is its default. An empty layout and a layout reset with nothing
  ticked are refused (`dashboard_widgets.min_one`).
- Dismissals: `WizardPreferences(session, user_id)` (`auth/wizard_preferences.py`)
  with `dismissed()`, `dismiss(key)`, `restore_all()`, all async; keys this
  build does not know are left out. The Setup section's open state stays per
  browser (`WizardPreferenceStore.setup_open` / `keep_setup_open`): it is how
  one page looks, and moving it was not asked. A bearer token still reads the
  hub without dismissals, as before.
- Carry-over runs at startup in the same task as the storage sweep and before
  it (the sweep deletes files older than 30 days). With Redis storage there
  are no files and nothing is carried over. It is idempotent by "a row the
  member has wins"; a family that fails half way keeps nothing and is tried
  again at the next start.
- The Watch band asks `GET /dashboard/watch` on its own; it shows skeletons
  while the forecast runs, and no other part waits for it.
- Drag: pointer events in `gridEditing.ts`; the grid reorders as the pointer
  crosses widgets and saves once on release. Alt+Arrow (Up/Left back,
  Down/Right on) works with Edit layout off too, as before. Resize: a button
  per widget in Edit layout, stepping through the allowed sizes.
- The page chooses grid or bands from the window's width (below 768px), and
  follows a resize; the old page chose once on the server.
- Customize works on the grid as it is now; the old one used the layout read
  at page load (the inventory's "watch out" about a drag undone by a save).
- The title is 32px (`spa-text-title`), not 34px: the type scale has no 34.
  The edit banner is `k-warning-strip` (notice sand), not Tailwind amber.
- Scenarios taken: KAL-DSH-013, 016, 017, 018, 019.
- First load, measured on the seeded demo family (1,544 transactions,
  Prophet installed), from the unlock to the last widget, at 1360px:
  NiceGUI page cold 10.41 s (first widget 0.20 s, the cold Prophet fit in
  the month card held every widget after it), warm 0.27 s; phone warm 0.26 s.
  SPA page (layout and shell, with placeholder widgets: W2 and W3 not merged)
  cold 0.31 s, warm 0.13 s; the phone with the Watch band's first forecast
  0.63 s, warm 0.12 s. KAL-DSH-013 holds the widgets' data back 3 s and finds
  every cell on the page within 2.5 s.
- Fidelity loop on 1c and 1f (merged page). Which widgets a band shows is
  the member's layout, as the old page drew it (KAL-DSH-007): the seeded
  default has balance_card, quick_actions and the extra cards ticked, so
  they stay where the artboards sample fewer. Quick actions on a phone sit
  two to a line, dense and in sentence case. Customize on a phone moved from
  a row above the hero to the foot of the bands, so the hero is first (1f).
- Not taken from the artboards, and why: the sidebar's spacing, the header
  and the phone tab bar's add button are the shell's, shared by every
  screen (not restyled for one artboard); the title is spa-text-title 32px
  (1c draws 34, the scale has no 34); the attention banner is 14px (1c
  draws 15, the scale has no 15). The hero's small cents (17px on 46, 1f)
  are a theme rule, `.37em`, beside the theme's 46px figure.
- The phone budgets card needs a count the API did not give: the
  budget-variance answer now carries budgeted_count and over_count
  (KAL-DSH-032). The cashflow chart is drawn without animation: the net
  line's discs only appeared once the animation had run.
- After thirteen critique rounds `check 1f` passes and `check 1c` fails on
  one row only: the full drawer's 16px gap (`.spa-nav` in shell.css), which
  the critic called a deviation in some rounds and open in others. The
  full drawer is drawn on 1c and 1d only (every other artboard uses the
  mini rail, gap 0), but shell.css is in every ported screen's source hash,
  so changing it means reshooting every SPA report: the coordinator's call.
- The balance change now reads "+1,830.00 PLN since 1 Jul 2026" (no arrow
  or percent), the eyebrow "July 2026 · 3 days in", the banner button "Open
  wizard", the month footer "Net worth"; the phone month figures keep their
  cents (rounding money is the server's).

### Lane W2 notes

- Routes (`api/v1/dashboard_money.py`, `DashboardMoneyService`): `GET /dashboard/balance`,
  `/dashboard/month`, `/dashboard/watch`, `/dashboard/prediction`,
  `/dashboard/net-worth-trend`. `month`, `watch` and `net-worth-trend` take `currency`
  (the member's, `^[A-Z]{3}$`, default PLN) for net worth. Reused as they are:
  `/reports/cashflow`, `/reports/savings-rate`, `/reports/ytd`, `/credit/cards`;
  `/reports/safe-to-spend` gains `bar` (the three shares clamped at zero and normalised
  to 100, and `free_shown`).
- The Watch band (W1) reads `/dashboard/watch` and `/dashboard/prediction`; the latter
  is also `money/PredictionFigure.vue`, a figure W1 can mount as it is.
- Net worth trend: a dashboard route, not `/net-worth/sheet`, which draws 13 months and
  carries the whole sheet; the widget draws 12, as before.
- The prediction is cached "for the day" by keying the forecast cache by day
  (`_ForecastCacheKey.day`). Before, a process kept yesterday's forecast, which ends a
  day short of 30 days ahead, so the 30-day balance read as a dash from day two on.
- Total balance still adds balances without conversion, as `ReportService.total_balance`
  does; net worth converts. Not hidden, not changed.
- Phone versions (month band, flat hero, 120px cashflow sketch) are chosen in the widget
  below 768px (`useNarrow`, the theme's breakpoint), not by the page.
- Old "zł" is now the session currency (`moneyText`): new keys `dashboard.sts_rate_money`,
  `dashboard.sts_over_money`; `dashboard.widget_failed`, `dashboard.widget_loading` for
  every widget's state.
- Type: sizes the old widgets wrote as Tailwind classes are theme classes `k-dash-*`
  (`views/theme.py`). Measured side by side at 1280x800 and 390x844, light and dark: the
  same set of text sizes on both pages, no overflow, no console errors.
- Scenarios taken: KAL-DSH-020 to 029. KAL-DSH-005 stays `@manual` (its eyebrow and
  budget-variance parts are W1's and W3's); 006 and 015 stay covered by their service
  tests.

### Lane W3 notes

- Data: one GET per card under `/api/v1/dashboard/` (`api/v1/dashboard_activity.py`):
  `action-items`, `budget-variance`, `top-merchants`, `largest-expenses`,
  `upcoming-planned`, `recent-transactions`. Windows, limits and the 110 percent
  severity live in `DashboardActivityService`; the merchants window in
  `ReportService.recent_merchants_window` (30 days up to yesterday; the report's own
  endpoint keeps taking its window from the caller).
- Posting an occurrence reuses `POST /payment-calendar/post`, which already refuses a
  date that is not due or not the plan's. Dismissing: the dashboard has no dismiss
  control (the old one had none either); `action-items` filters with the store the
  wizard hub reads, the same way `wizard_hub.read_hub` does, so W1's move of that store
  changes both in one place.
- Largest expenses now count as `/reports/largest-transactions` does: future dates and
  personal-loan money are left out (the widget used `largest_transactions`, which kept
  them).
- A planned transfer reads unsigned and neutral (plan default), an income plus.
- Recent rows carry `tone` from the server (income in, expense out, a transfer leg or
  zero flat). Long descriptions, accounts and categories are cut with an ellipsis; the
  old table cut descriptions at 45 characters and let a long account push Amount off
  the card.
- Narrow (phone) rendering of Needs attention and Recent transactions follows
  `useNarrow()` (`screens/dashboard/narrow.ts`, below 768px), live on resize.
- After Post the card reads its own list again; the old page reloaded the whole page.
- Scenarios taken: KAL-DSH-030 (post a due occurrence), KAL-DSH-031 (the activity
  cards' figures). KAL-DSH-010 is the balance card's (W2), not this lane's.


### Coordinator notes

- **Merges.** W1 first, then W2 and W3. Conflicts: `api/v1/__init__.py` (one
  router line each), `widgets.ts` (W1's typed map, all fifteen entries sorted),
  `docs/bdd.md` and these notes (both kept), the generated client (regenerated).
- **One Watch route.** W1 and W2 both served `GET /dashboard/watch`. W2's is kept: it
  leaves the 30-day balance to `GET /dashboard/prediction`, so the forecast holds up
  nothing else, which is what the folded plan asked. W1's `DashboardWatchService`,
  route and schema are removed; `WatchBand.vue` reads both routes. W1's watch tests
  run against W2's route unchanged.
- **One phone check.** W2's `useNarrow` in `moneyText.ts` and W3's `narrow.ts` were
  the same media query; `narrow.ts` is kept and W2's widgets import it.
- **Dismissals.** W3's action items read `WizardPreferenceStore.dismissed()`, which
  W1 replaced; they now read `WizardPreferences(session, user_id).dismissed()`, as the
  hub does.
- **Fixed after the merge, found by the full e2e run:**
  - The demo instance's notice (KAL-PLT-001) lived in the NiceGUI page frame, so it
    was gone with the dashboard. `GET /session` gains `demo_banner`, `PATCH /session`
    takes `demo_banner_dismissed: true` (the key the NiceGUI frame reads), and the SPA
    shell shows the notice (`shell/DemoBanner.vue`).
  - Signing out from the dashboard went to `/login?redirect_to=/`: widget requests
    refused once the session ended won the race. While a sign-out runs, `leave()`
    follows only its `/login` (`web/src/browser.ts`).
  - Grid cells and the hero's split segments carried `aria-label` without a role;
    they have `role="group"` and `role="img"`. The KNOWN accessibility entry for `/`
    on the phone is gone, and the chore is ticked.
  - Tests moved, not loosened: the phone tests read the Vue page's figure, band
    figure and chart classes; the dark first-paint test opens `/settings`, a page
    NiceGUI still draws; the dashboard's post test clears the plans earlier files on
    its worker left due today, since the card shows six.
- **Fidelity.** `check 1f` passes. `check 1c` has one open row: the full drawer's
  gap between entries (16px in `web/src/shell/shell.css`, 3px in 1c). The shell is
  shared by every SPA page and is in every ported screen's source hash, so changing
  it restales every fidelity report; left for the owner. `1d` cannot be shot: the
  harness finds the dark toggle by an icon text the SPA's outlined icon does not
  expose (a harness change, maintainer only; now in `spa-fidelity-dashboard-shell`).
- **Chores.** The total balance's mixed currencies, ADR-031 and the old dashboard's
  theme classes went to `chores.md`; the largest-transactions chore of wave A is
  ticked. The 1d harness gap is not a chore: it is in `spa-fidelity-dashboard-shell`.
- **Shell changes that `/` in the SPA needed** (W1 and W3): the bell reads its list
  again after a notification is opened, since the page no longer reloads; tapping
  the current page's entry closes the overlay drawer, since the route does not
  change; `useOpenPage` keeps a `#part`, for the banner's `/wizard#attention`.
- **Owner decisions of 2026-12-30.**
  - `check 1c` and `check 1d` leave this plan's acceptance for
    `spa-fidelity-dashboard-shell` (harness). 1c's last open row is the shared
    shell's drawer spacing, which every SPA page shares and every ported screen's
    fidelity hash covers; 1d needs `restyle_fidelity.py` to find the SPA's dark
    toggle, which only a maintainer session may change. The 1c critiques stay
    committed as they are.
  - Owner trial: the owner tried the dashboard on the trial app, wide and on a
    phone, with Customize and Edit layout, and accepted it ("Jest w porządku").
- **Rewritten dashboard e2e assertions** (the gate's warning on
  `test_dashboard_customize.py`, `test_dashboard_desktop.py`, `test_dashboard_mobile.py`).
  W1 moved them onto the SPA's `tests/e2e/dashboard.py` helper; none was dropped for
  a page that still behaves so:
  - NiceGUI-only steps went with the NiceGUI page: the resize hook reaching a cell,
    `POST /_dashboard/layout` being ok and the `body.dash-editing` class. In their
    place the SPA's own: `PUT /api/v1/dashboard/layout` answers 200, the editing
    banner shows, and every cell has a handle and a resize button.
  - The legacy KPI test now checks the exact order (`cashflow_chart`, `balance_card`,
    `month_card`) on two loads, which also proves one copy of each card, where the old
    one counted the cards and checked the order on one load.
  - The Customize dialog's title check lives in the helper that opens the dialog.
  - The phone tests read the Vue page's figure, band figure and chart classes.

## Implementation

Landed on 2026-12-30 (PR #593).

| SHA | Author | Date | Message |
|---|---|---|---|
| `4980e30c` | Dawid Adamski | 2026-12-30 | Merge pull request #593 from DawidAdamski/plan/spa-insight-wave-c |

**Files changed:**
- alembic/versions/b0c1c0d4432f_member_preferences.py
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/design/restyle/fidelity/1c.md
- docs/design/restyle/fidelity/1f.md
- docs/harness/runs/spa-insight-wave-c.jsonl
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/dashboard-first-load-speed.md
- docs/plans/spa-fidelity-dashboard-shell.md
- docs/plans/spa-insight-wave-c.md
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/dashboard.py
- src/kaleta/api/v1/dashboard_activity.py
- src/kaleta/api/v1/dashboard_money.py
- src/kaleta/api/v1/reports.py
- src/kaleta/api/v1/session.py
- src/kaleta/api/v1/wizard_hub.py
- src/kaleta/auth/session.py
- src/kaleta/auth/wizard_preferences.py
- src/kaleta/db/audit.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/models/__init__.py
- src/kaleta/models/member_preference.py
- src/kaleta/schemas/analysis.py
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/dashboard.py
- src/kaleta/schemas/dashboard_activity.py
- src/kaleta/schemas/dashboard_money.py
- src/kaleta/services/dashboard_activity_service.py
- src/kaleta/services/dashboard_layout_service.py
- src/kaleta/services/dashboard_money_service.py
- src/kaleta/services/forecast_service.py
- src/kaleta/services/member_preference_service.py
- src/kaleta/services/preference_carry_over.py
- src/kaleta/services/report_service.py
- src/kaleta/services/wizard_action_service.py
- src/kaleta/spa.py
- src/kaleta/static/vendor/sortable.min.js
- src/kaleta/views/__init__.py
- src/kaleta/views/dashboard.py
- src/kaleta/views/dashboard_widgets/__init__.py
- src/kaleta/views/dashboard_widgets/balance_card.py
- src/kaleta/views/dashboard_widgets/budget_variance_month.py
- src/kaleta/views/dashboard_widgets/cashflow_chart.py
- src/kaleta/views/dashboard_widgets/constants.py
- src/kaleta/views/dashboard_widgets/credit_utilization.py
- src/kaleta/views/dashboard_widgets/helpers.py
- src/kaleta/views/dashboard_widgets/largest_transactions.py
- src/kaleta/views/dashboard_widgets/layout.py
- src/kaleta/views/dashboard_widgets/month_card.py
- src/kaleta/views/dashboard_widgets/month_expenses.py
- src/kaleta/views/dashboard_widgets/month_income.py
- src/kaleta/views/dashboard_widgets/month_net.py
- src/kaleta/views/dashboard_widgets/net_worth.py
- src/kaleta/views/dashboard_widgets/net_worth_trend.py
- src/kaleta/views/dashboard_widgets/predicted_30d.py
- src/kaleta/views/dashboard_widgets/quick_actions.py
- src/kaleta/views/dashboard_widgets/recent_transactions.py
- src/kaleta/views/dashboard_widgets/registry.py
- src/kaleta/views/dashboard_widgets/safe_to_spend.py
- src/kaleta/views/dashboard_widgets/savings_rate_kpi.py
- src/kaleta/views/dashboard_widgets/savings_rate_trend.py
- src/kaleta/views/dashboard_widgets/top_merchants.py
- src/kaleta/views/dashboard_widgets/total_balance.py
- src/kaleta/views/dashboard_widgets/upcoming_planned.py
- src/kaleta/views/dashboard_widgets/wizard_actions.py
- src/kaleta/views/dashboard_widgets/ytd_summary.py
- src/kaleta/views/settings/features_tab.py
- src/kaleta/views/theme.py
- tests/backup_helpers.py
- tests/e2e/dashboard.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_dashboard_account_overflow.py
- tests/e2e/test_dashboard_activity.py
- tests/e2e/test_dashboard_customize.py
- tests/e2e/test_dashboard_desktop.py
- tests/e2e/test_dashboard_layout.py
- tests/e2e/test_dashboard_mobile.py
- tests/e2e/test_dashboard_money.py
- tests/e2e/test_dashboard_transfer_sign.py
- tests/e2e/test_mfa.py
- tests/e2e/test_navigation.py
- tests/e2e/test_page_shell.py
- tests/e2e/test_wizard_hub.py
- tests/integration/test_api_dashboard_money.py
- tests/integration/test_dashboard_activity_api.py
- tests/integration/test_dashboard_layout_api.py
- tests/integration/test_member_preferences.py
- tests/integration/test_session_shell.py
- tests/integration/test_session_writes.py
- tests/integration/test_wizard_hub_api.py
- tests/unit/services/test_dashboard_layout_rules.py
- tests/unit/services/test_forecast_service.py
- tests/unit/views/test_dashboard_bands.py
- tests/unit/views/test_dashboard_cards.py
- tests/unit/views/test_dashboard_layout.py
- tests/unit/views/test_dashboard_phone_widgets.py
- tests/unit/views/test_wizard_actions_widget.py
- web/src/browser.ts
- web/src/components/charts.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/generated/theme.css
- web/src/money.ts
- web/src/screens.ts
- web/src/screens/dashboard/CustomizeDialog.vue
- web/src/screens/dashboard/DashboardBands.vue
- web/src/screens/dashboard/DashboardGrid.vue
- web/src/screens/dashboard/DashboardScreen.vue
- web/src/screens/dashboard/WatchBand.vue
- web/src/screens/dashboard/WidgetCell.vue
- web/src/screens/dashboard/dashboardText.ts
- web/src/screens/dashboard/gridEditing.ts
- web/src/screens/dashboard/layoutMoves.ts
- web/src/screens/dashboard/money/PredictionFigure.vue
- web/src/screens/dashboard/money/SectionCard.vue
- web/src/screens/dashboard/money/WidgetState.vue
- web/src/screens/dashboard/money/money.css
- web/src/screens/dashboard/money/moneyCharts.ts
- web/src/screens/dashboard/money/moneyText.ts
- web/src/screens/dashboard/narrow.ts
- web/src/screens/dashboard/widgets.ts
- web/src/screens/dashboard/widgets/ActivityCard.vue
- web/src/screens/dashboard/widgets/BalanceCard.vue
- web/src/screens/dashboard/widgets/BudgetVarianceMonth.vue
- web/src/screens/dashboard/widgets/CashflowChart.vue
- web/src/screens/dashboard/widgets/CreditUtilization.vue
- web/src/screens/dashboard/widgets/LargestTransactions.vue
- web/src/screens/dashboard/widgets/MonthCard.vue
- web/src/screens/dashboard/widgets/NetWorthTrend.vue
- web/src/screens/dashboard/widgets/QuickActions.vue
- web/src/screens/dashboard/widgets/RecentTransactions.vue
- web/src/screens/dashboard/widgets/SafeToSpend.vue
- web/src/screens/dashboard/widgets/SavingsRateTrend.vue
- web/src/screens/dashboard/widgets/TopMerchants.vue
- web/src/screens/dashboard/widgets/UpcomingPlanned.vue
- web/src/screens/dashboard/widgets/WizardActions.vue
- web/src/screens/dashboard/widgets/YtdSummary.vue
- web/src/shell/AccountMenu.vue
- web/src/shell/AppShell.vue
- web/src/shell/DemoBanner.vue
- web/src/shell/NavEntry.vue
- web/src/shell/NotificationBell.vue
- web/src/shell/navigation.ts
- web/src/stores/session.ts
- web/tests/app.test.ts
- web/tests/browser.test.ts
- web/tests/dashboard.test.ts
- web/tests/dashboardActivity.test.ts
- web/tests/dashboardMoney.test.ts
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
