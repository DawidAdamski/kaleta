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
  it is missing or zero, at most 366). Settings, still NiceGUI, writes it; PATCH does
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
