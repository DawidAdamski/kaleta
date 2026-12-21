---
plan_id: spa-screens-insight
title: Port the dashboard, reports and wealth screens
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the dashboard, reports and wealth screens

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

The screens that read and draw: mostly charts and tables over data the API already aggregates.

This is a parent plan: one `spa-screen-<name>` plan and one pull request per
screen, following `docs/architecture/porting-a-screen.md`. The inventory may
merge or drop entries.

## Screens

- Dashboard (`dashboard.py`, `dashboard_widgets/`)
- Report landing page and the 11 ready-made reports (`reports_canned/`)
- Report builder (`reports/`)
- Net worth (`net_worth.py`), investments (`investments.py`)
- Credit (`credit.py`), credit calculator (`credit_calculator.py`)

## Points to watch

- Widgets load independently, so one slow widget does not hold the others. This is what `dashboard-first-load-speed` asks for.
- Widget order is saved per member (ADR-31). Keep the stored format.
- The ready-made reports share one frame. Build it once.
- Net worth is specified by artboard `3b`, and `net-worth-investments-placement` is folded in here.

## Scope

- In: the screens above, the rules they hide moved into services, the old views
  deleted, their end-to-end tests ported.
- Not in scope: new features, a new look, screens of other groups.

## Acceptance criteria

- `test ! -e src/kaleta/views/dashboard.py`
- `test ! -e src/kaleta/views/reports`
- `test ! -e src/kaleta/views/reports_canned`
- `test ! -e src/kaleta/views/net_worth.py`
- `uv run python scripts/restyle_fidelity.py check 3b`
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
