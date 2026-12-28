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

### Lane B3 notes

- Funds page: one answer, `GET /reserve-funds/board?show=all|goals`, carries every
  card's band, percent, survival months, month ticks, goal pace state, release
  account and reservoir level and width (`kaleta.core.reservoir`, moved out of the
  view); the 24 derived targets ride along, so the form's hint needs no call. `show`
  and `layout` stay in the address; `?focus=<id>` scrolls to the card and marks it
  (KAL-FND-005).
- Fund page: new `history` (with `limit`, `has_more`), `payments` (POST, and PUT to
  link one), `funding`, `suggestions/link`, `monthly-contribution` (the preview of a
  typed amount) and `folded-groups` (GET/PUT, cookie sessions only, the NiceGUI key
  `irregular_collapsed:<id>`). The plan gains `is_archived`, `backing_account_name`,
  `funding` (state and default start), `due_soon` per item, and label keys and links
  for derived lines and groups.
- Recording a payment is one commit (TransactionService.create and create_transfer
  take `commit=False`); closing a goal too. A contribution or close without a date is
  dated today on the server.
- Watch-out confirmed by a test: the funding transfer had no `target_account_id`,
  so posting it never fed the fund (test_the_planned_transfer_reaches_the_funds_account
  fails with the old line: target None). Fixed: the target is set, an existing
  transfer is matched by its route, and one planned before the fix (found by its
  description) gets the target when re-planned.
- Plan defaults applied: an archived fund keeps its page, read only, and the API
  refuses its writes (`errors.irregular_item.fund_archived`, KAL-IRR-012); deleting an
  item asks first (KAL-IRR-013). An unreadable payment date is refused at the field
  instead of becoming today.
- Group headers are a plain button over a slide, not `q-expansion-item`: axe's
  label-content-name-mismatch fires on its header (the icon's ligature text).
