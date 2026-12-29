---
plan_id: spa-insight-wave-b
title: Port the insight screens, wave B (net worth, investments, credit)
area: frontend
effort: large
status: archived
archived_at: 2026-12-29
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the insight screens, wave B

Parent: [spa-screens-insight](../spa-screens-insight.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/insight.md`.

## Intent

Wave A moved the reports. The rest of the insight group goes out in three pull
requests, as the owner decided on 2026-12-29: this wave takes the wealth and credit
screens; wave C takes the dashboard; wave D takes the report builder. Each page
moves to the Vue SPA over `/api/v1`, its rules move to services, its NiceGUI view
is deleted, and its end-to-end tests are ported or written.

## Screens and lanes

One agent per lane, each in its own worktree with its own PostgreSQL, at most three
lane databases at once beside `kaleta-testpg`. The lanes touch different services
and routers; they share only the generated client, `screens.ts`, `PORTED_PATHS`,
the inventory rows, i18n files and `docs/bdd.md`.

- **W1 net worth**: `/net-worth`, built from artboard `3b`, with the net-worth
  statement merged into it (the owner's decision of wave A):
  `/reports/net-worth-statement` becomes a 302 to `/net-worth`, which gains the
  statement's CSV export. Physical assets get their API (create, update, delete).
  Folds in the draft plan `net-worth-investments-placement` (the investments list
  moves out of the hero row, below the chart). The statement's card leaves the
  report library.
- **W2 investments**: `/investments`. Its API exists (`api/v1/holdings.py`); the
  page and the schema rules (stripped names, upper-cased currency) move.
- **W3 credit**: `/credit`, with a credit router (cards, loans, a loan's schedule)
  and one atomic create of account and profile. Folds in the draft plan
  `credit-card-existing-account`: a new card can use an existing CREDIT account
  without a profile, and a card's profile can move to another such account
  (KAL-CRD-009, KAL-CRD-010).
- **W4 credit calculator**: `/credit-calculator`, with a stateless simulation
  endpoint that computes in `Decimal` in a service (equal and decreasing
  installments, monthly overpayment, savings from it). W4 starts when one of the
  first three lanes is merged.

## Scope

- In: the pages above; the API they need, with integration tests; their rules moved
  into services and schemas; their views deleted; their e2e tests ported, and
  characterisation e2e tests first where the inventory found none (physical assets,
  credit cards and loans, the calculator's amounts); the net-worth-statement redirect.
- The calculator's scenarios KAL-CRD-001 to 008 are corrected to what the page does
  (owner's decision): no loan type select, no comparison summary, no lump-sum
  overpayment. Those features go to the chore inbox.
- Not in scope: the dashboard (wave C) and its credit-utilization widget; the
  report builder (wave D); currency for physical assets; a price history on
  investments; editing or deleting loans.

## Acceptance criteria

- `test ! -e src/kaleta/views/net_worth.py`
- `test ! -e src/kaleta/views/reports_canned/net_worth_statement.py`
- `test ! -e src/kaleta/views/investments.py`
- `test ! -e src/kaleta/views/credit.py`
- `test ! -e src/kaleta/views/credit_calculator.py`
- `test ! -e docs/plans/net-worth-investments-placement.md`
- `test ! -e docs/plans/credit-card-existing-account.md`
- `uv run python scripts/restyle_fidelity.py check 3b`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the four pages on the trial app and accepts their look and behaviour.

## BDD

Scenarios keep their ids and meaning, except KAL-CRD-001 to 008, which are
corrected to the page. New: KAL-CRD-009 and 010 (reserved by the folded plan), and
one scenario each for physical assets (create, edit, delete), the net-worth CSV,
the statement redirect, and the credit page's cards and loans. Each is tagged
`@automated` when its test passes.

## Open questions

- Amounts and the default currency: the old pages print "zł" or take the currency
  from NiceGUI storage. Default: the member's currency from `GET /session`, through
  `money.ts`, as wave A did.
- Net worth's account rows show an owed balance as `-abs(balance)`, the statement
  the raw one. Default: the API returns the signed balance and a side; the page
  shows a liability as a positive amount owed under Liabilities, and an overpaid
  card as an asset-side credit (as the archived `net-worth-chart-negative-liabilities`
  split does).
- `has_unknown_rates` is never shown. Default: the page says which accounts were
  counted at 1:1 because no rate was known.
- Month labels of the chart come from the server locale. Default: the API returns
  year and month; the page writes the label.
- The CSV of the merged statement lists accounts only, while the totals include
  physical assets and holdings. Default: the CSV lists every line the totals add up
  (accounts, physical assets, holdings), with a side column.
- Credit: a loan's remaining balance comes from the schedule, not the ledger.
  Default: keep it, and the page says "by schedule".
- Credit: a loan's schedule is loaded per loan. Default: loaded when the loan is
  expanded, first 6 rows and a count, as the page shows today.
- Credit: "use an existing account" is the default when at least one CREDIT
  account has no profile (the folded plan's proposal).
- Calculator: a 0% rate is refused today although the formula handles it.
  Default: allowed (KAL-CRD-008 says so).
- Calculator: the view computes in float, the service in `Decimal`. Default:
  `Decimal`, with expected amounts pinned by a characterisation test of the old
  page first; differences of a grosz are recorded in the notes.
- Investments: the link picker shows the 50 newest candidates. Default: kept, and
  loaded when the dialog opens.

## Implementation notes

(each lane writes under its own heading)

### Lane W3 notes

- Open questions of this lane, taken at their defaults: a loan's remaining balance
  stays by schedule and the page says so ("Remaining by schedule"); the schedule is
  read when a loan is opened (`GET /credit/loans/{id}/schedule?limit=6`, rows and a
  total); "use an existing credit account" is the default when a CREDIT account has
  neither a card nor a loan. A card's money is in its account's currency, as before.
- API: `/api/v1/credit` with `GET/POST /cards`, `PATCH /cards/{card_id}`,
  `GET /accounts` (credit accounts without a card or loan), `GET/POST /loans`,
  `GET /loans/{loan_id}/schedule`. Closes the `CreditService` gap of
  `spa-api-gaps.md` (Insight wave). Loans keep no edit or delete (out of scope).
- Writes: `add_card` and `add_loan` flush the new account and commit once with the
  profile; a failure half-way leaves no account (integration test). A profile on an
  account that has a card or a loan is a `ConflictError`, on another type a
  `ValidationError`, both at `account_id`; `create_card`/`create_loan` got the same
  guard. A second profile at the same moment hits the unique constraint and is a
  `ConflictError` too.
- "Without a profile" means no card and no loan: a loan's account cannot take a card.
- Rules moved: utilization level (`utilization_level`, low under 30%, high from 70%,
  on the 4-place share, so 299.99 of 1000 is medium as before) and a loan's progress
  are on `CardView`/`LoanView`; the dashboard widget still has its own copy (wave C).
- Request rules of the old form, now in `CardCreate`/`CardUpdate`/`LoanCreate` with
  translated keys: stripped non-blank name of at most 100, limit and principal above
  0, owed and floor 0 or more, APR 0 to 100 (rounded to 2 places), days 1 to 28,
  terms 1 to 600. A blank start date is today. `min_payment_pct` left out is 2%.
  The old `CreditCardProfile*`/`LoanProfile*` schemas are unchanged.
- Differences from the old page: a card has an Edit button (terms and account);
  fields are the SPA's standard ones, not dense outlined; weights follow the
  `spa-text-*` scale (old 600/700 are 500); a blank day or term is refused at its
  field instead of falling back to 1/25/60 (the SPA client must send them); refusals
  stand at their field instead of a toast.
- Scenarios: KAL-CRD-009 and 010 (folded plan), new KAL-CRD-011 to 014.

### Lane W2 notes

- Open questions of this lane, as decided by their defaults: the amounts use the
  member's currency from `GET /session` (the new holding's currency field starts
  with it); the link picker shows the 50 newest candidates, read when "Link
  payment" is pressed, not with the page. With none, a warning says so and no
  dialog opens, as before.
- Rules moved into `schemas/holding.py`: the name and symbol are stripped and a
  blank name is refused (`errors.investment.name_required`); the currency is
  stripped, upper-cased and must be three ASCII letters (`errors.investment.currency`);
  units and prices refuse more than 8 and 6 decimal places, and numbers their
  column cannot hold, with keys of their own (Pydantic's `decimal_max_places` has
  no message in the member's language); the note is bounded at 2,000 characters;
  a linked `transaction_id` is an int32 row id. The service no longer repeats the
  clean-up. Link refusals name `field="transaction_id"`.
- A blank currency is refused, where the old page fell back to the member's own.
  The setting is per browser, so a bearer client has none for the server to use;
  the page fills the field in instead.
- Differences from the old page: the list of purchases stays open across a save
  (the old page reloaded and folded it); "Save" of the link dialog waits for a
  choice instead of a warning toast; a refused save is named at its field instead
  of the toast "Fill in the name, the units and the price"; only the first refusal
  of a request is shown, as on every SPA page; the row buttons use `spa-text-small`
  (12px) instead of 10px; the form's Save button has no check icon (FormDialog).
- Deleting a purchase still happens without a question, as before.
- New scenario KAL-INV-010 (a holding refused at its field).

### Lane W4 notes

- Open questions of this lane, taken at their defaults: a 0% rate is worked out
  (12,000 at 0% for 12 months is 1,000.00 a month); the maths is `Decimal` in
  `LoanSimulationService`, behind `POST /api/v1/credit/simulation` (stateless; it
  depends on `get_session` like every v1 route); amounts are in the member's currency.
- The service keeps the old page's rules so that its pinned amounts hold: the balance
  and interest keep every digit, each month is rounded to the grosz (half up), the
  totals add up the rounded months (so 30,000 at 9.5% for 36 months costs 34,595.64,
  not 30,000 + 4,595.58), an overpayment is capped at what is left, a schedule stops
  under half a grosz.
- Grosz differences from the float page: 3,000 random loans at rates up to 20% differ
  in about one shown amount in 2,000, by 0.01. Round numbers in decreasing
  installments hit exact half-grosz interest, which the floats rounded down at random:
  300,000 at 7.5% for 600 months shows 563,439.00 of interest instead of 563,436.54.
  At 40-50% over 500+ months the float page drifted by up to 4.86 zł (its 1,000 at
  50% for 600 months ended owing 0.01); the `Decimal` schedule ends at 0.00.
- Request rules (new, the NiceGUI fields only clamped): amount above 0 (the field's
  minimum of 1,000 is gone), rate 0 to 50 to two places, term 1 to 600, extra 0 or
  more, all at their field with translated keys; an empty amount is "Write a number".
- Differences from the old page: a refusal stands at its field and hides the
  figures; "finish 9y 2m earlier earlier" lost its second "earlier"; on a phone the
  results go under the form instead of beside it, 118px past the screen; the balance
  chart draws whole amounts (`300 000`) instead of thousands (`300k`, "tys. PLN");
  the term and the time saved are translated (`30 l.`); weights follow the
  `spa-text-*` scale; amounts in the fields show two places.
- KAL-CRD-001 to 008 rewritten to the page and `@automated` (e2e, with amounts).
  Not built, for the chore inbox: a loan type select, a comparison summary of equal
  and decreasing installments, a one-off (lump-sum) overpayment.

### Lane W1 notes

- Open questions, defaults taken: the page asks `GET /net-worth/sheet` in the session's
  currency; a liability row shows the amount owed, unsigned, in the expense colour
  (3b draws a minus: recorded as a deviation), an overpaid card is on the asset side;
  the accounts and holdings counted 1:1 are named in a note under the bar; the API
  returns year and month and the page writes the month in the member's language; the
  CSV lists accounts, physical assets and holdings with a side column, the amounts of
  each side adding up to its total.
- The loans note keeps the old page's words and link. 3b counts the loans and their
  sum; the sheet does not read personal loans, and adding that is a feature beyond the
  port (chore inbox candidate).
- Physical assets: deleted from inside the edit dialog, since 3b gives a row one
  pencil. A save reads the sheet again, so the totals follow (the old page left them
  stale). The asset schemas are stricter: a stripped, non-blank name of at most 100,
  a value of 0 or more, a note of at most 500.
- The investments are a full-width card under the two sides (KAL-DSH-014, the folded
  plan); the CSV export sits at the foot of the page. Both are 3b deviations.
- Scenario ids taken: KAL-NWT-001 to 005 (new prefix), KAL-DSH-014 (folded plan).
- Card totals keep the currency code (`692 500.00 PLN`), where 3b writes bare
  figures: the member's currency need not be złoty, the rows under a total are bare,
  so the card names it once, as the old page did; `test_investments.py` reads the
  investments total with its code (KAL-INV-003) and is not changed by the port.

### Coordinator notes

- **Merges.** W3 (credit) fast-forwarded; W4 (calculator) branched from it and was
  merged after W2 (investments); W1 (net worth) last. Shared lists took the union of
  both sides; the `main.py` NiceGUI registrations kept none of the four pages;
  `api/v1/__init__.py` includes both the credit and the assets router; the two
  accessibility dialog tests were both kept. Generated files were regenerated.
- **Fidelity 3b.** `check 3b` reads the shots in the gitignored `.fidelity/3b`. They
  were copied from W1's worktree, where `shoot 3b` and the last critique ran on the
  same page code that was merged (no other lane touched `web/src/screens/net-worth/`
  or the sheet API); `check 3b` then passed.
- **Folded plans.** `docs/plans/README.md` rows of `credit-card-existing-account` and
  `net-worth-investments-placement` now say they were folded into this plan.
- **Number fields.** The floor of `test_number_fields_round.py` is 2 after the
  merges (6 after /credit, 2 after /credit-calculator).
- **Chore inbox.** The calculator's never-built features, `list_loans`' missing type
  filter, net worth's loans note, and the report leftovers went to `chores.md`.
- **Owner trial.** On 2026-12-29 the owner tried the four pages on the trial app and
  accepted them ("Jest w porzadku"). They missed the old pages' drawing animations;
  that went to the chore inbox as a design pass for later.
- **Gate review fixes.** Editing a card's terms is new (the old page had no edit), so
  it got KAL-CRD-015 and `test_change_a_cards_terms`. The race branch of
  `CreditService._commit_profile` (IntegrityError → 409 `credit.err_account_taken_now`)
  got `test_a_second_card_saved_at_the_same_moment_is_a_conflict`, which fails with a
  500 when the branch is removed. `unrated_names` got a holding case
  (`test_a_holding_counted_one_to_one_is_named_too`).
- **Removed view tests.** `tests/unit/views/test_net_worth_chart.py` was deleted with
  `views/net_worth.py`, whose `net_worth_chart_options`, `sheet_balance` and
  `split_figure` it tested. Its claims moved to `web/tests/netWorth.test.ts`: the
  liabilities stacked on the assets from zero with no dots, the figures written as the
  old page did, and the CSV of the totals. Two claims were missing at first and were
  added after the gate's critic named them: the liabilities band's name says it is
  stacked, and the fills' opacity. The old test bound the opacity at 0.25 or less;
  the new one pins artboard 3b's own values, .22 for the assets and .26 for the
  liabilities, which the page draws.
- **Gate attempt 2.** The acceptance run of `verify.sh --e2e` failed once with no code
  change after attempt 1 (its log was not kept); the gate's own verify run right after
  it, and a rerun by hand, were both VERIFY OK with 605 e2e.

## Implementation

Landed on 2026-12-29 (PR #591).

| SHA | Author | Date | Message |
|---|---|---|---|
| `ef780cbe` | Dawid Adamski | 2026-12-29 | Merge pull request #591 from DawidAdamski/plan/spa-insight-wave-b |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/design/restyle/fidelity/3b.md
- docs/harness/runs/spa-insight-wave-b.jsonl
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/credit-card-existing-account.md
- docs/plans/net-worth-investments-placement.md
- docs/plans/spa-insight-wave-b.md
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/assets.py
- src/kaleta/api/v1/credit.py
- src/kaleta/api/v1/net_worth.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/schemas/asset.py
- src/kaleta/schemas/credit.py
- src/kaleta/schemas/holding.py
- src/kaleta/schemas/loan_simulation.py
- src/kaleta/schemas/net_worth.py
- src/kaleta/services/asset_service.py
- src/kaleta/services/credit_service.py
- src/kaleta/services/investment_service.py
- src/kaleta/services/loan_simulation_service.py
- src/kaleta/services/net_worth_service.py
- src/kaleta/spa.py
- src/kaleta/views/credit.py
- src/kaleta/views/credit_calculator.py
- src/kaleta/views/investments.py
- src/kaleta/views/net_worth.py
- src/kaleta/views/reports_canned/__init__.py
- src/kaleta/views/reports_canned/formatters.py
- src/kaleta/views/reports_canned/net_worth_statement.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_credit.py
- tests/e2e/test_credit_calculator.py
- tests/e2e/test_investments.py
- tests/e2e/test_navigation.py
- tests/e2e/test_net_worth.py
- tests/e2e/test_reports.py
- tests/integration/test_api_credit.py
- tests/integration/test_api_credit_simulation.py
- tests/integration/test_investments_api.py
- tests/integration/test_net_worth_api.py
- tests/unit/schemas/test_asset_schema.py
- tests/unit/services/test_loan_simulation_service.py
- tests/unit/views/test_net_worth_chart.py
- tests/unit/views/test_number_fields_round.py
- web/src/components/charts.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/screens.ts
- web/src/screens/credit-calculator/CreditCalculatorScreen.vue
- web/src/screens/credit-calculator/ScheduleTable.vue
- web/src/screens/credit-calculator/balanceChart.ts
- web/src/screens/credit-calculator/calculatorText.ts
- web/src/screens/credit/CardForm.vue
- web/src/screens/credit/CardItem.vue
- web/src/screens/credit/CreditScreen.vue
- web/src/screens/credit/LoanForm.vue
- web/src/screens/credit/LoanItem.vue
- web/src/screens/credit/credit.css
- web/src/screens/credit/creditText.ts
- web/src/screens/investments/HoldingCard.vue
- web/src/screens/investments/HoldingForm.vue
- web/src/screens/investments/InvestmentsScreen.vue
- web/src/screens/investments/LinkDialog.vue
- web/src/screens/investments/PriceForm.vue
- web/src/screens/investments/PurchaseForm.vue
- web/src/screens/investments/investText.ts
- web/src/screens/net-worth/AssetForm.vue
- web/src/screens/net-worth/NetWorthScreen.vue
- web/src/screens/net-worth/SheetCard.vue
- web/src/screens/net-worth/netWorthChart.ts
- web/src/screens/net-worth/netWorthText.ts
- web/src/screens/reports/catalog.ts
- web/tests/credit.test.ts
- web/tests/creditCalculator.test.ts
- web/tests/investments.test.ts
- web/tests/netWorth.test.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
