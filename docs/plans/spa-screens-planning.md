---
plan_id: spa-screens-planning
title: Port the planning screens
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the planning screens

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

The screens about the future: budgets, planned payments, funds and the financial wizard.

This is a parent plan: one `spa-screen-<name>` plan and one pull request per
screen, following `docs/architecture/porting-a-screen.md`. The inventory may
merge or drop entries.

## Screens

- Budgets (`budgets/`), budget plan (`budget_plan/`), budget builder (`budget_builder.py`)
- Payment calendar (`payment_calendar.py`), planned transactions (`planned_transactions.py`), subscriptions (`subscriptions/`)
- Forecast (`forecast.py`)
- Funds: irregular (`irregular_fund.py`), safety (`safety_funds.py`)
- Wizard: hub (`wizard.py`), scenarios, unplanned radar, pay yourself, monthly readiness, annual review
- Gifts (`gifts.py`), personal loans (`personal_loans/`)

## Points to watch

- `payment_calendar_page` and `forecast_page` are among the largest functions in the app. Extract their calculations first, in a separate pull request.
- A forecast can take seconds. The screen must stay usable meanwhile.
- The wizard hub is specified by artboard `3d`, and
  `wizard-action-items-explained` is folded in here.

## Scope

- In: the screens above, the rules they hide moved into services, the old views
  deleted, their end-to-end tests ported.
- Not in scope: new features, a new look, screens of other groups.

## Acceptance criteria

- `test ! -e src/kaleta/views/budgets`
- `test ! -e src/kaleta/views/payment_calendar.py`
- `test ! -e src/kaleta/views/forecast.py`
- `test ! -e src/kaleta/views/wizard.py`
- `test ! -e src/kaleta/views/subscriptions`
- `uv run python scripts/restyle_fidelity.py check 3d`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD

No new ids. The existing scenarios of these screens keep their ids and their
meaning; a scenario that is still `@manual` is automated before its screen is
ported.

## Touchpoints

- `web/src/`, `src/kaleta/views/`, `src/kaleta/services/`, `tests/e2e/`,
  `docs/bdd.md`

## Open questions

- Order inside the group. Default: smallest first, so the shared components
  exist before the largest screen needs them.

## Implementation notes

(filled in as work progresses)
