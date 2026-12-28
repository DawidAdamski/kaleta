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

### Lane B1 notes

- **Dismissals: bridged, not moved.** A table needs a migration, which this wave
  has none of. They stay in the browser's session storage under the keys NiceGUI
  always used (`wizard_mentor_dismissed`, `wizard_onboarding_open`), now read and
  written only through `kaleta.auth.wizard_preferences.WizardPreferenceStore`: by
  the API (`PUT /wizard/dismissals/{key}`, `DELETE /wizard/dismissals`,
  `PUT /wizard/setup-section`), the dashboard banner and Settings' reset. The hub
  filters on the server. Per browser, as before; moving them to the member is a
  later plan with a migration.
- **Eyebrow** (open question): counts only the suggestions still waiting
  (`waiting`), as the default says (KAL-SET-010).
- **Needs attention** (draft plan `wizard-action-items-explained`, folded in): a
  section of its own between the suggestion and Setup, grouped by section, most
  urgent first; three or more of one kind are one row with a count that opens to
  their names (threshold 3, the draft's proposal). Suggestions appear there
  except dismissed ones and the one the card shows. The dashboard banner's button
  and its "+N more" row open `/wizard#attention`. Artboard `3d` has no such
  section: a deviation for the critic to record.
- **KAL-SET-001..012** rewritten to the hub's Setup section (plan default) and
  automated (integration and e2e).
- **Routines**: all 14 have a page, so the "Not built" label and footnote are
  gone; the count line still reads "14 ready · 0 not built yet".
- **Monthly readiness**: the read writes nothing (the old page created the month's
  row). Copy and the stage-3 mark are one commit. A bill is acknowledged only for
  a plan the family has (404 otherwise); every occurrence of a plan shares one
  state, and the page shows the API's answer, so a weekly bill's boxes agree at
  once. Month names come from `Intl` in the member's language. "Review
  transactions" opens the ledger over last month (no uncategorised filter exists).
  Not changed, recorded: the page always shows the server's current month even
  when the month-end item asks to plan the next one (a month picker is a
  feature); stage 2's "actual" is still the expected-share estimate, said in the
  API description; amounts carry no currency, as before.
- **Pay yourself**: windows 6/12/24 only (stricter request; the service still
  takes any). The answer carries the final buffer, required months, the first
  day of next month, the accounts (first two by name are the default) and
  `create_refusal_key` (fewer than two accounts, or a salary of 0.00, which the
  plan schema refuses). A plan name is collapsed and must not be blank
  (`CollapsedText`, stricter). The create button is disabled after a success
  until something in the form changes, and offers "Open in Planned". The legend
  sits above the chart (it overlapped the axis on the old page).
- **?focus links**: `wizard_action_service.py` writes none to this lane's pages.

### Lane B2 notes

`/wizard/subscriptions` moved to `web/src/screens/wizard/subscriptions/`.

- **One read.** `GET /subscriptions/panel` answers totals, current and cancelled rows
  (with `cadence_kind`, `can_mute`, `can_cancel`, `can_reactivate`, the note's preview),
  30-day renewals, candidates, 90-day groups with their total, the tree's categories,
  `tree_ready` and the window used. It settles due cancellations and ends due mutes
  first; `GET /subscriptions/` settles too.
- **Opening the page writes only when the tree needs it.** The read never seeds.
  When `tree_ready` is false the page sends `POST /subscriptions/category-tree` once,
  in the session's language, and shows the panel after it. KAL-SUB-005, -006 and
  KAL-CAT-011 keep their wording. The set-up is one commit under the tree lock
  (it was up to three commits).
- **Candidates by key.** `payee.<id>.<bucket>` or `merchant.<blind index>.<bucket>`;
  track, plan and dismiss detect again on the server (404 `candidate_gone` when the
  key is no longer found). Tracking with its re-filed history, and a plan with its
  linked charges, are one write each; `PlannedTransactionService.add` is `create`
  without the commit (B6 can reuse it for the radar).
- **Detector window.** `subscriptions_detector_days` is in the session (0 or none:
  730, at most 1825) and the page passes it as `window_days`.
- **BDD defaults applied.** KAL-WAC-002: `?focus=<id>` scrolls to the row and marks
  it (`aria-current`). Mute: the scheduler and the panel read end a mute when
  `muted_until` comes; new scenario KAL-SUB-012.
- **Rules made stricter.** Only an active subscription is muted or cancelled (409);
  reactivating an active one without a pending cancellation is a 409. Create and
  update trim the name, make a blank URL or note null, take whole days (empty is
  30 on create) and `MoneyAmount`; an update cannot null `name`, `amount`,
  `cadence_days`, `auto_renew` or `status`. Refusals carry `message_key` and
  `field` (category outside the tree, unknown payee). A re-file checks that the
  category is in the tree. Every 404 of the router carries
  `errors.subscription.not_found`.
- **Differences from the old page.** An edit sends only changed fields, so it no
  longer clears `payee_id` (the watch-out). The track dialog starts empty for an
  unknown merchant instead of on the first category (KAL-SUB-008 says unset).
  The root's pseudo-group is named after the root category, not a fixed
  "Subscriptions". Fields are the SPA's standard ones, not NiceGUI's dense outlined.
  The cancel date is required at the field (it was a toast).
- **Removed with the view:** `parse_subscription_form`, `SubscriptionFormError`,
  `category_group_monthly_total`; their tests now test `SubscriptionCreate`.


### Lane B6 notes

`/wizard/unplanned-radar` and `/wizard/annual-review` moved to
`web/src/screens/wizard/unplanned-radar/` and `.../annual-review/`. Gaps closed:
`UnplannedRadarService` and `AnnualReviewService` (spa-api-gaps, Planning).

- **Radar: candidates by key.** `payee.<id>` or `merchant.<blind index>` (no amount
  bucket: the radar groups by source alone). Plan and dismiss detect again on the
  server; 404 `errors.unplanned_radar.candidate_gone` when the key finds nothing. The
  client never sends transaction ids, cadence or payee. `GET /unplanned-radar/` gives
  candidates, the summary and the planned section in one read.
- **Radar: sent or left out.** In the plan request a field left out is the
  candidate's; `category_id: null` is a plan without a category (the watch-out: the
  old dialog could not clear it); a null `account_id`, `name`, `amount` or
  `start_date` is refused at its field. The page sends every field as it stands. The
  suggested category is null when it is not for expenses (the old page hid it the same
  way); the service refuses a non-expense one at `category_id`
  (`PlannedTransactionService.add`). Conversion uses `add` plus `link_history`, one
  commit (lane B2's pattern); a log line no longer carries the payee's name.
- **Radar: planned section.** Kept its honest label "Planned with linked history"
  and hint (it lists hand-linked charges too). No account in the family: the
  account field is refused at the field ("Choose one."), instead of the old warning
  toast before the dialog opened.
- **Review: nothing held between preview and apply.** `POST /annual-review/carry`,
  `/carry/diff`, `/carry/apply` take `{year, adjustments: {category_id: pct}}` and
  build the next year's plan on the server each time, so a budget changed in between
  is carried as it is now (tested). Apply is `YearlyPlanService.apply`, one write
  (wave A). The confirm says that next-year budgets the plan does not cover stay
  (the watch-out on the diff).
- **Review: rules made stricter.** A per cent is rounded to 0.01 and refused outside
  -100 to 1000 at `adjustments.<id>` (the old page raised one below -100 to -100).
  The carry refuses a year outside this year and five back (`year`); the summary
  reads such a year as the current one, as the old page did. Adjust needs an amount
  above zero (`MoneyAmount`). Only what step 3 lists can be adjusted or dropped
  (404 `commitment_not_found`), so a cancelled subscription or an item of an archived
  fund is not touched through it. Adjusting a subscription and the item that reserves
  for it is one commit (it was two).
- **Review: plan defaults applied.** "Keep" is a label only and the page says so
  (`annual_review.keep_hint`); "Drop" asks first (KAL-ANR-004, new, e2e cancels
  once then confirms). A summary row carries `difference` and `over_plan`, the
  summary `difference_total` and `years`.
- **?focus links**: `wizard_action_service.py` writes none to these two pages.
- **E2E year**: the review e2e used 2021, which leaves the five-year window on
  2027-01-01; it now uses the oldest year offered, counted from today.
