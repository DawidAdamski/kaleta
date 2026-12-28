---
plan_id: spa-planning-wave-b
title: Port the planning screens, wave B (the financial wizard and its pages)
area: frontend
effort: large
status: archived
archived_at: 2026-12-28
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the planning screens, wave B

Parent: [spa-screens-planning](../spa-screens-planning.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/planning.md`. Wave A:
[spa-planning-wave-a](spa-planning-wave-a.md).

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
  gone; the count line read "14 ready · 0 not built yet" until the 3d critique,
  and reads "14 ready" now (see the coordinator notes).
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

### Lane B4 notes

- API: `/api/v1/gifts` (`api/v1/gifts.py`). `GET /grid?year=` writes nothing; a
  family that never had an occasion gets the defaults from
  `POST /occasions/defaults`, in the session's language, which the page sends once
  when the grid says `started: false`. Every cell write (`PUT`/`DELETE
  /years/{y}/cells/{p}/{o}`, `PUT /cells/{id}/note`, `PUT`/`DELETE
  /cells/{id}/bought`) answers with the year's grid, so the totals are the
  server's. People and occasions share `/{people|occasions}/…` routes (add,
  rename, move, removal preview, archive). Every gap the inventory lists is closed.
- Rules moved: the default occasions and their names (`GiftService.start`); an
  amount is rounded to the grosz by `MoneyAmount` and must be 0 or more; an amount
  keeps the note and a note keeps the amount (separate routes, no resend); a note
  or a bought mark needs a cell (by its id); the copy source is always the year
  before (`copy_from_year`, `POST /years/{y}/copy-previous`); the removal preview
  returns the year it names and the archive takes that year back; the year switcher
  stops at 2000 and 2100 (`previous_year`/`next_year`).
- Stricter requests: a name is stripped and at most 100 characters; a taken name
  is refused at the field `name` (was a toast); ids are int32; the picker's
  `search` is at most 100 characters and `limit` at most 200.
- Saving a cell: on leaving it or on Enter, only when the amount changed (no save
  per key). The writes of the page run one after another (`queue.ts`); only the
  last answer is shown, and when that one is refused the grid is read again.
- Emptying a cell deletes the gift with its note and unlinks its expenses, as
  before, but asks first now (plan default for one-click deletes): KAL-GFT-008,
  automated by `test_emptying_a_gift_asks_first` (cancels once, then confirms).
- The bought picker searches the server by description, amount or date, so an
  expense older than the newest 50 can be linked; it says when more are left out.
- The focus links do not apply (`?focus=`): `wizard_action_service.py` writes no link to gifts.
- Lane B4 did not touch the irregular-fund service: the fund reads
  `GiftService.summary`, which it left as it was. Lane B3 changed that service and
  moved the fund page to the SPA in the same wave; KAL-GFT-002 passes on the merged
  branch.
- Differences from the old page: buttons and figures as before, but amounts are
  in `k-mono` and in the member's decimal sign (`200,00` in Polish); a name over
  240px is cut with an ellipsis instead of widening its column; the cell is a text
  box (`inputmode=decimal`), not a number spinner.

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
- The link candidates (`link-candidates`) take `include_ids` (max 1,000): the edit dialog shows the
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

### Coordinator notes

- **Lanes and memory**: six lanes, at most three lane databases at once beside
  `kaleta-testpg`; B4 to B6 started as B2, B1 and B3 finished. No OOM.
- **Merges**: the shared lists (`PORTED_PATHS`, `screens.ts`, the accessibility
  `PAGES`, `main.py`) were joined in order; generated files were regenerated, never
  merged by hand. The number-field floor of `test_number_fields_round.py` went
  28 → 15 over the wave, each step to the count left.
- **Fixes after the lanes**:
  - The categories screen's count badge was white on Quasar red (3.7:1) and green
    (2.8:1); axe skips a one-digit badge, so it failed only once subscriptions
    seeded a tenth expense category in the accessibility run. It takes `red-9` and
    `green-9` now (outside the wave's screens, needed for verify).
  - Lane B3's fund form sent `backing_mode: account` on every save, so editing a
    fund kept in an envelope would have turned it into an account-backed fund. An
    edit of an envelope fund sends no backing now; a vitest fails without the fix.
  - Two Covers lines of lane B3 did not start their docstrings, so spec_coverage
    counted them for nothing.
  - The drawer test reads the safety funds' name in the top bar, as for the payment
    calendar: the page keeps its NiceGUI title "Safety & Reserve Funds".
  - The salary e2e sets a salary of 5,000 before it looks for the transfer button:
    with the shared e2e data the worst month can be 0.00, and the ported panel then
    rightly offers no transfer and says why.
  - The ledger helper `TransactionForm.choose` scrolls to the option when typing its name did not
    focus it within three seconds: Quasar's search forgets the typed text after a
    pause between keys, which a loaded run made once more.
- **Artboard 3d**: three critic rounds; the last has no open row and `check 3d`
  passes. Recorded deviations: the shared header, the Needs attention panel (a
  working feature the artboard does not draw), seeded counts, and all fourteen
  routines having a page. Each routine got a one-line description
  (`wizard.step_<key>_short`, English and Polish); the long text stays in its tooltip.
- **Open question left to the owner**: the subscription dot on the payment calendar
  stays grey.
- **Type ignores (rule 10)**: the four `@computed_field  # type: ignore[prop-decorator]`
  lines in `schemas/annual_review.py` and `schemas/scenario.py` are the documented
  mypy workaround for pydantic's computed fields, as `schemas/budget.py` and
  `schemas/irregular_item.py` already have on main. The `return-value` ignore in
  `PlannedTransactionService.create` is the line main had; lane B2 only moved it
  when it split `add` out.
- **Assertions removed (rule 4)**, each with where it went:
  - The subscriptions e2e file (`test_subscriptions.py`) was rewritten around one page object
    (lane B2); the same names, amounts, cadences and sections are asserted through it.
  - In `test_api_reserve_funds.py` the count of reserve-fund operations is 26, not 17,
    since lane B3 added the board, history, payment, funding and fold routes.
  - In `test_loan_ledger_link.py` and `test_personal_loan_service.py` the tests of
    `parse_loan_form` and `parse_repayment_form` went with those NiceGUI form
    parsers (lane B5); the same rules are refused by the request schemas now and
    tested in the loans API tests. The test of `compute_remaining`, which lane B5
    removed with them although the function stays, is back.
- **The subscriptions tree set-up under the lock** (lane B2) takes
  `lock_category_tree` and commits once. A unit test runs two set-ups at once on two
  connections of its own (the shared unit connection holds every session in one
  transaction, where a lock cannot be seen) and finds one root with eight children;
  without the lock it finds two trees.
- **Gate attempt 2**: the hub's fund-attention e2e failed in the full run, because
  other tests' funds made the hub fold four funds into one row (KAL-WAC-007); the
  test now reads the folded row too and deletes its own fund.
- **Owner trial (2026-12-28)**: the owner tried the ten screens on the trial app and
  accepted their look and behaviour ("wygląda wszystko w porządku"), which is the
  manual acceptance criterion.

## Implementation

Landed on 2026-12-28 (PR #585).

| SHA | Author | Date | Message |
|---|---|---|---|
| `0dcc3aa4` | Dawid Adamski | 2026-12-28 | Merge pull request #585 from DawidAdamski/plan/spa-planning-wave-b |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/design/restyle/fidelity/3d.md
- docs/harness/runs/spa-planning-wave-b.jsonl
- docs/plans/spa-planning-wave-b.md
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/annual_review.py
- src/kaleta/api/v1/forecast.py
- src/kaleta/api/v1/gifts.py
- src/kaleta/api/v1/monthly_readiness.py
- src/kaleta/api/v1/personal_loans.py
- src/kaleta/api/v1/reserve_funds.py
- src/kaleta/api/v1/salary.py
- src/kaleta/api/v1/subscriptions.py
- src/kaleta/api/v1/unplanned_radar.py
- src/kaleta/api/v1/wizard_hub.py
- src/kaleta/auth/fund_folds.py
- src/kaleta/auth/session.py
- src/kaleta/auth/wizard_preferences.py
- src/kaleta/core/cadence.py
- src/kaleta/core/reservoir.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/schemas/annual_review.py
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/gift.py
- src/kaleta/schemas/irregular_item.py
- src/kaleta/schemas/monthly_readiness.py
- src/kaleta/schemas/personal_loan.py
- src/kaleta/schemas/reserve_fund.py
- src/kaleta/schemas/salary.py
- src/kaleta/schemas/scenario.py
- src/kaleta/schemas/subscription.py
- src/kaleta/schemas/unplanned_radar.py
- src/kaleta/schemas/wizard_hub.py
- src/kaleta/services/annual_review_service.py
- src/kaleta/services/category_service.py
- src/kaleta/services/gift_service.py
- src/kaleta/services/irregular_item_service.py
- src/kaleta/services/monthly_readiness_service.py
- src/kaleta/services/personal_loan_service.py
- src/kaleta/services/planned_transaction_service.py
- src/kaleta/services/reserve_fund_board.py
- src/kaleta/services/reserve_fund_service.py
- src/kaleta/services/salary_service.py
- src/kaleta/services/scenario_service.py
- src/kaleta/services/subscription_service.py
- src/kaleta/services/subscription_settlement_scheduler.py
- src/kaleta/services/transaction_service.py
- src/kaleta/services/unplanned_radar_service.py
- src/kaleta/services/wizard_hub_service.py
- src/kaleta/spa.py
- src/kaleta/views/annual_review.py
- src/kaleta/views/components/forecast_chart.py
- src/kaleta/views/components/reservoir.py
- src/kaleta/views/dashboard_widgets/wizard_actions.py
- src/kaleta/views/gifts.py
- src/kaleta/views/irregular_fund.py
- src/kaleta/views/monthly_readiness.py
- src/kaleta/views/personal_loans/__init__.py
- src/kaleta/views/personal_loans/dialogs.py
- src/kaleta/views/personal_loans/helpers.py
- src/kaleta/views/personal_loans/page.py
- src/kaleta/views/personal_loans/rows.py
- src/kaleta/views/safety_funds.py
- src/kaleta/views/settings/features_tab.py
- src/kaleta/views/subscriptions/__init__.py
- src/kaleta/views/subscriptions/constants.py
- src/kaleta/views/subscriptions/dialogs.py
- src/kaleta/views/subscriptions/helpers.py
- src/kaleta/views/subscriptions/page.py
- src/kaleta/views/subscriptions/rows.py
- src/kaleta/views/theme.py
- src/kaleta/views/wizard.py
- src/kaleta/views/wizard_salary.py
- src/kaleta/views/wizard_scenarios.py
- src/kaleta/views/wizard_unplanned_radar.py
- tests/e2e/ledger.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_annual_review.py
- tests/e2e/test_categories.py
- tests/e2e/test_debt_tracking.py
- tests/e2e/test_gifts.py
- tests/e2e/test_irregular_fund.py
- tests/e2e/test_monthly_readiness.py
- tests/e2e/test_navigation.py
- tests/e2e/test_pay_yourself_salary.py
- tests/e2e/test_reserve_funds.py
- tests/e2e/test_savings_goals.py
- tests/e2e/test_setup_wizard.py
- tests/e2e/test_subscriptions.py
- tests/e2e/test_unplanned_radar.py
- tests/e2e/test_wizard_hub.py
- tests/e2e/test_wizard_scenarios.py
- tests/integration/test_annual_review_api.py
- tests/integration/test_api_gifts.py
- tests/integration/test_api_personal_loans.py
- tests/integration/test_api_reserve_funds.py
- tests/integration/test_api_scenarios.py
- tests/integration/test_error_i18n_irregular_items.py
- tests/integration/test_funds_screen_api.py
- tests/integration/test_monthly_readiness_api.py
- tests/integration/test_salary_api.py
- tests/integration/test_session_writes.py
- tests/integration/test_subscriptions_panel_api.py
- tests/integration/test_unplanned_radar_api.py
- tests/integration/test_wizard_hub_api.py
- tests/unit/core/test_reservoir.py
- tests/unit/services/test_loan_ledger_link.py
- tests/unit/services/test_personal_loan_service.py
- tests/unit/services/test_subscription_service.py
- tests/unit/services/test_subscription_tree_lock.py
- tests/unit/views/test_forecast_chart.py
- tests/unit/views/test_number_fields_round.py
- tests/unit/views/test_wizard_index.py
- tests/unit/views/test_wizard_scenarios.py
- web/src/components/ConfirmDialog.vue
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/generated/theme.css
- web/src/screens.ts
- web/src/screens/categories/CategoryGroup.vue
- web/src/screens/forecast/forecastChart.ts
- web/src/screens/gifts/GiftBoughtDialog.vue
- web/src/screens/gifts/GiftCell.vue
- web/src/screens/gifts/GiftLane.vue
- web/src/screens/gifts/GiftNameDialog.vue
- web/src/screens/gifts/GiftNoteDialog.vue
- web/src/screens/gifts/GiftsScreen.vue
- web/src/screens/gifts/queue.ts
- web/src/screens/wizard/annual-review/AdjustForm.vue
- web/src/screens/wizard/annual-review/AnnualReviewScreen.vue
- web/src/screens/wizard/annual-review/CarryCard.vue
- web/src/screens/wizard/annual-review/CarryDialog.vue
- web/src/screens/wizard/annual-review/CommitmentsCard.vue
- web/src/screens/wizard/annual-review/SummaryCard.vue
- web/src/screens/wizard/annual-review/review.css
- web/src/screens/wizard/annual-review/reviewText.ts
- web/src/screens/wizard/hub/AttentionPanel.vue
- web/src/screens/wizard/hub/MentorCard.vue
- web/src/screens/wizard/hub/SetupSection.vue
- web/src/screens/wizard/hub/WizardScreen.vue
- web/src/screens/wizard/hub/routines.ts
- web/src/screens/wizard/hub/setup.ts
- web/src/screens/wizard/monthly-readiness/MonthlyReadinessScreen.vue
- web/src/screens/wizard/monthly-readiness/StageCard.vue
- web/src/screens/wizard/pay-yourself/PayYourselfScreen.vue
- web/src/screens/wizard/pay-yourself/salaryChart.ts
- web/src/screens/wizard/personal-loans/LoanCard.vue
- web/src/screens/wizard/personal-loans/LoanForm.vue
- web/src/screens/wizard/personal-loans/PersonalLoansScreen.vue
- web/src/screens/wizard/personal-loans/RepaymentForm.vue
- web/src/screens/wizard/personal-loans/loansText.ts
- web/src/screens/wizard/safety-funds/ArchivedFundCard.vue
- web/src/screens/wizard/safety-funds/CloseGoalDialog.vue
- web/src/screens/wizard/safety-funds/ContributeDialog.vue
- web/src/screens/wizard/safety-funds/FundCard.vue
- web/src/screens/wizard/safety-funds/FundForm.vue
- web/src/screens/wizard/safety-funds/FundReservoir.vue
- web/src/screens/wizard/safety-funds/FundingCard.vue
- web/src/screens/wizard/safety-funds/FundsScreen.vue
- web/src/screens/wizard/safety-funds/HistoryCard.vue
- web/src/screens/wizard/safety-funds/IrregularFundScreen.vue
- web/src/screens/wizard/safety-funds/ItemForm.vue
- web/src/screens/wizard/safety-funds/ItemsCard.vue
- web/src/screens/wizard/safety-funds/LinkSuggestionDialog.vue
- web/src/screens/wizard/safety-funds/PaymentForm.vue
- web/src/screens/wizard/safety-funds/SuggestionsCard.vue
- web/src/screens/wizard/safety-funds/fundText.ts
- web/src/screens/wizard/safety-funds/irregularText.ts
- web/src/screens/wizard/scenarios/DeltaForm.vue
- web/src/screens/wizard/scenarios/ScenariosScreen.vue
- web/src/screens/wizard/scenarios/scenarioText.ts
- web/src/screens/wizard/subscriptions/CancelDialog.vue
- web/src/screens/wizard/subscriptions/CandidateRow.vue
- web/src/screens/wizard/subscriptions/RefileDialog.vue
- web/src/screens/wizard/subscriptions/SubscriptionForm.vue
- web/src/screens/wizard/subscriptions/SubscriptionRow.vue
- web/src/screens/wizard/subscriptions/SubscriptionsScreen.vue
- web/src/screens/wizard/subscriptions/TrackDialog.vue
- web/src/screens/wizard/subscriptions/subscriptionText.ts
- web/src/screens/wizard/unplanned-radar/CandidateRow.vue
- web/src/screens/wizard/unplanned-radar/PlanForm.vue
- web/src/screens/wizard/unplanned-radar/PlannedRow.vue
- web/src/screens/wizard/unplanned-radar/UnplannedRadarScreen.vue
- web/src/screens/wizard/unplanned-radar/radarText.ts
- web/tests/annualReview.test.ts
- web/tests/gifts.test.ts
- web/tests/safetyFunds.test.ts
- web/tests/scenarios.test.ts
- web/tests/subscriptions.test.ts
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
