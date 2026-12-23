---
plan_id: spa-planning-wave-a
title: Port the planning screens, wave A (budgets, plans, calendar, forecast)
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the planning screens, wave A

Parent: [spa-screens-planning](spa-screens-planning.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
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

### Lane A3 notes

- `/planned` is on the SPA (`web/src/screens/planned/`); the NiceGUI view and its
  payee combobox (`views/components/payee_field.py`) are deleted.
- API: `GET /planned-transactions/` answers `PlannedTransactionListItem` (the old
  fields plus account, target account, category and payee names, `signed_amount`
  and `next_occurrence`), in three queries whatever the length of the list. New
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
