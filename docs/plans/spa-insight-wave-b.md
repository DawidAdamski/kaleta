---
plan_id: spa-insight-wave-b
title: Port the insight screens, wave B (net worth, investments, credit)
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the insight screens, wave B

Parent: [spa-screens-insight](spa-screens-insight.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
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
