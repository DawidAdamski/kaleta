---
plan_id: spa-planning-wave-b
title: Port the planning screens, wave B (the financial wizard and its pages)
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the planning screens, wave B

Parent: [spa-screens-planning](spa-screens-planning.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/planning.md`. Wave A:
[spa-planning-wave-a](archive/spa-planning-wave-a.md).

## Intent

Wave A moved the screens about money already planned. This wave moves the
rest of the planning group, the financial wizard and the pages it leads to,
so that no planning screen is left on NiceGUI. Each screen moves to the Vue
SPA over `/api/v1`, its rules move to services, its NiceGUI view is deleted,
and its end-to-end tests are ported. One pull request for the whole wave, as
the owner asked (fewer PRs, one plan per group).

## Screens and lanes

One agent per lane, each in its own worktree with its own PostgreSQL. At most
three lane databases run at the same time, beside the owner's `kaleta-testpg`:
four at once killed it by OOM in wave A. Lanes B1 to B3 run first, B4 to B6
when a slot frees.

- **B1 wizard hub**: `/wizard` (artboard `3d`), `/wizard/monthly-readiness`,
  `/wizard/pay-yourself` (`views/wizard.py`, `monthly_readiness.py`,
  `wizard_salary.py`). Folds in draft plan `wizard-action-items-explained`
  (leave-nicegui: "fold into the port of its screen"). Owns the dismissals
  of wizard suggestions, which three screens share: they move to the server
  for all three at once, or are bridged while both stacks run.
- **B2 subscriptions**: `/wizard/subscriptions` (`views/subscriptions/`). The
  largest API gap of the wave (totals, renewals, detector candidates, track,
  plan from a candidate, dismiss, mute, re-file and its dry run, by-category
  groups). Opening the page no longer writes: the subscriptions category tree
  is seeded by an explicit, idempotent write, and due cancellations settle on
  the server before a read.
- **B3 funds**: `/wizard/safety-funds` and `/wizard/safety-funds/{fund_id}`
  (`views/safety_funds.py`, `irregular_fund.py`). The fund detail's payments,
  history and funding have no API yet; this lane adds it. Recording a payment
  becomes one transaction (today two commits).
- **B4 gifts**: `/wizard/gifts` (`views/gifts.py`). Saving a cell is
  debounced, stale answers are dropped, and the `data-testid` values the e2e
  tests use are kept.
- **B5 loans and scenarios**: `/wizard/personal-loans` (`views/personal_loans/`)
  and `/wizard/scenarios` (`views/wizard_scenarios.py`). Scenarios use the
  forecast chart of wave A (`components/EChart.vue`, `forecastChart.ts`); the
  what-if list lives in component state only (KAL-WIF-006).
- **B6 radar and review**: `/wizard/unplanned-radar` and
  `/wizard/annual-review` (`views/wizard_unplanned_radar.py`,
  `annual_review.py`). The radar re-detects a candidate on the server instead
  of trusting the client's transaction ids; converting a candidate becomes one
  transaction.

Every `?focus=<id>` link the wizard actions write (funds, loans,
subscriptions) is honoured by the ported page: it scrolls to and marks that
row.

## Scope

- In: the screens above; the API they need, with integration tests; their
  rules moved into services; their views deleted; their e2e tests ported;
  their `@manual` scenarios automated where the page does what they say.
- Not in scope: new features beyond what the scenarios already promise; a new
  look beyond artboard `3d`; draft plan `subscription-charge-matching` (its
  own plan; its "Check past charges" button comes with it); the insight,
  import and identity groups; the API contract generator (chores, after 0.13).

## Acceptance criteria

- `test ! -e src/kaleta/views/wizard.py`
- `test ! -e src/kaleta/views/monthly_readiness.py`
- `test ! -e src/kaleta/views/wizard_salary.py`
- `test ! -e src/kaleta/views/subscriptions`
- `test ! -e src/kaleta/views/safety_funds.py`
- `test ! -e src/kaleta/views/irregular_fund.py`
- `test ! -e src/kaleta/views/gifts.py`
- `test ! -e src/kaleta/views/personal_loans`
- `test ! -e src/kaleta/views/wizard_scenarios.py`
- `test ! -e src/kaleta/views/wizard_unplanned_radar.py`
- `test ! -e src/kaleta/views/annual_review.py`
- `uv run python scripts/restyle_fidelity.py check 3d`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the screens on the trial app and accepts their look and behaviour.

## BDD

The scenarios keep their ids and meaning. Where the inventory found a scenario
that says something the page never did, the default below applies and the
change is listed in the Implementation notes.

- KAL-WAC-002 (focus on a subscription): implemented, with the other focus links.
- KAL-SUB mute "one cycle": the server ends a mute when `muted_until` passes,
  as the scenario says; today nothing reads it.
- KAL-SET-001 to 012 describe a step-by-step Setup page the hub never had:
  corrected to the hub's Setup section, not built.
- KAL-RDY-001 to 007 (`@manual`): automated before the page moves.

## Open questions

- The hub's eyebrow counts dismissed suggestions too. Default: count only the
  waiting ones, so it agrees with the card.
- Annual review "Keep" saves nothing. Default: keep it as a label only, and say
  so on the page.
- Deleting a fund item, a loan repayment, and "Drop" in the annual review act
  at one click. Default: ask first, as wave A did for clearing a plan row,
  each with a scenario.
- Archived funds open their detail page today. Default: keep it, read only.
- Subscription charges on the payment calendar: grey dot (default, unchanged
  from wave A) or red. Waiting for the owner.

## Implementation notes

(filled in as work progresses; each lane writes under its own heading)

### Lane B5 notes

- Loans: a loan is saved with `counterparty_name`; the person is found or added
  in the same transaction (closes the inventory's get-or-create gap). Request
  schemas made stricter: currency is three letters (upper-cased), notes blank is
  none, principal and repayment amount round to the grosz, ids bounded to int32.
  The old form had these rules already (`parse_loan_form`).
- A mirrored repayment's category must be of the loan's
  `repayment_category_type` (new response field); refused at `link_category_id`.
- Totals: `by_currency` added; the page shows one line per currency. The old
  two sums stay in the answer for other clients, described as cross-currency.
- `link-candidates` takes `include_ids` (max 1,000): the edit dialog shows the
  loan's own linked transaction.
- Open-question default applied: removing a repayment asks first (KAL-DBT-006,
  e2e cancels once, then confirms). `?focus=<id>` marks and scrolls to the loan
  (KAL-DBT-008). KAL-DBT-007 covers refusals at their field and per-currency totals.
- Not done: paging of the loan list (a family's loans are few; the answer stays
  a plain list).
- Scenarios: `POST /forecast/simulation` (account, horizon 1–24 months, at most
  50 changes) returns history, changed forecast, baseline (only with changes), up
  to six pins with their point value, and the verdict with a serialised `outcome`.
  Refusals of a change carry message keys at `deltas.N.<field>`; a percent below
  -100 is `scenarios.bad_percent`. The horizon constants moved to `schemas.scenario`.
- A blank change name becomes the kind's name in the page (display only); the
  API requires a name. The cadence list stays monthly/quarterly/yearly in the page;
  the API accepts all cadences, as before.
- The chart is `forecastChartOption` of wave A, typed to accept any answer with
  points, baseline, scenarios and today. Monthly cashflow 0.00 reads neutral
  (`netTone`), not green as on the old page.
