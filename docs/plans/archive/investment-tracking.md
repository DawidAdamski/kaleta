---
plan_id: investment-tracking
title: Investment tracking — holdings, valuations and contributions in net worth
area: net-worth
effort: large
status: archived
archived_at: 2026-12-11
roadmap_ref: ../../roadmap.md
issue: 15
---

# Investment tracking — holdings, valuations and contributions in net worth

## Intent

Net worth today counts accounts and physical assets (`Asset`). Money in ETFs,
stocks, funds or bonds has nowhere to live: a user either leaves it out, so
net worth reads too low, or fakes it as an account and loses units, cost and
gain. This plan adds **holdings**: what was bought, how many units, at what
cost, what one unit is worth now. Their value is counted in net worth as an
investments bucket, and the money that paid for a purchase can be linked to
the ledger row it left on (GitHub issue #15, KAL-INV-001..004).

## Decisions (confirmed by the owner, 2026-12-10)

1. **Prices are entered by hand.** There is no market-data feed. A
   valuation is a unit price on a date. A feed is a later plan, see Not in
   scope.
2. **A holding has purchases (lots).** Cost basis is the sum of
   `units × unit_price` over its purchases, and units held is the sum of
   their units. KAL-INV-001's "10 units at 420.00" is one purchase.
3. **Valuations are kept as history**, not overwritten. The current value
   is units held × the latest valuation, or the last purchase price when
   there is no valuation yet. That history lets the monthly net-worth line
   price a holding at each month end, so investments do not appear as a
   jump in `delta_30d` / `delta_ytd`.
4. **A contribution links one purchase to one outflow row.** The row is an
   expense, or an outgoing transfer leg whose money did not land on another
   tracked account. If the money landed on a tracked account (a brokerage
   cash account kept in Kaleta), linking to the transfer would count the
   same money twice, once as account cash and once as holding value. The
   service therefore refuses that link with a `ValidationError` and tells
   the user to link the row that left the brokerage account. KAL-INV-004's
   transfer goes to a brokerage that is not a Kaleta account.
5. **"Categorised as an investment contribution" is the link itself.** The
   linked row shows an "Investment contribution" chip in the ledger, and the
   API exposes it. No category is assigned: a contribution is not spending,
   and putting it under an expense category would count it as spending in
   reports.
6. **Net worth gets a fourth bucket.** Investments sit next to accounts,
   physical assets and liabilities, and appear as a fourth segment of the
   balance-sheet bar. With no holdings the bar is the KAL-INV-005 bar
   unchanged.
7. **Currency per holding.** It is converted to the default currency the
   same way accounts are, and an unknown rate sets `has_unknown_rates`.
8. **Encryption.** The holding's name, symbol and note are `EncryptedText`.
   Units, prices and dates are plaintext numbers, as for `Asset`. ADR-35 and
   `docs/privacy.md` are updated to say so.

These choices get an ADR: **ADR-40 "Investment holdings: lots, manual
valuations, a net-worth bucket"**.

## Scope

1. **Models** (one new Alembic revision, made by `migration-creator`):
   - `Holding` (`holdings`):
     - `name`, encrypted.
     - `symbol`, encrypted, optional, e.g. "V80A".
     - `kind`: enum `InstrumentKind`, one of ETF, STOCK, BOND, FUND, OTHER.
     - `currency`: `String(3)`.
     - `note`, encrypted.
     - `archived`.
   - `HoldingPurchase` (`holding_purchases`):
     - `holding_id`: FK, `CASCADE`.
     - `purchased_on`: date.
     - `units`: `Numeric(20,8)`, > 0.
     - `unit_price`: `Numeric(18,6)`, ≥ 0.
     - `transaction_id`: FK `transactions.id`, `SET NULL`, unique, nullable.
       This is the contribution link.
   - `HoldingValuation` (`holding_valuations`):
     - `holding_id`: FK, `CASCADE`.
     - `valued_on`: date.
     - `unit_price`: `Numeric(18,6)`.
     - Unique on (`holding_id`, `valued_on`). A second price on the same day
       replaces the first.
2. **`InvestmentService`**, with typed errors from `kaleta.exceptions`:
   - holdings: create (with a first purchase), get, list, update, archive,
     delete;
   - purchases: add, edit, delete;
   - `set_valuation(holding_id, valued_on, unit_price)`;
   - `snapshot(as_of)`: per holding, units, cost basis, unit price, value and
     gain (absolute and %), plus totals;
   - `link_contribution(purchase_id, transaction_id)` and
     `unlink_contribution(purchase_id)`, with the checks of Decision 4.
3. **Net worth.** In `NetWorthService` and its summary:
   - `total_investments` and an investments breakdown;
   - `total_assets` and `net_worth` include investments;
   - the monthly history prices holdings at each month end (Decision 3);
   - `balance_sheet_split` gains the investments part.

   `NetWorthSnapshotResponse` (`GET /api/v1/net-worth/`) gains
   `total_investments`.
4. **API `api/v1/holdings.py`**, behind `require_api_auth` like the other
   routers, with Pydantic schemas in `schemas/holding.py`:
   - CRUD for holdings;
   - `POST /{id}/purchases`;
   - `POST /{id}/valuations`;
   - `PUT` / `DELETE /purchases/{pid}/contribution`.

   Transaction responses gain `investment_contribution: bool`.
5. **Page `/investments`.** Nav entry in "Insight", after Net worth, with the
   `nav.investments` key.
   - A table of holdings: name, symbol, units, cost basis, price, value and
     gain, plus totals.
   - "Add holding" dialog: name, symbol, kind, currency, first purchase.
   - Per holding: add a purchase, update the price, link or unlink a
     purchase's contribution (a transaction picker, like the gift "bought"
     picker), archive, delete.
   - The Net worth page shows the investments total and breakdown.
   - The ledger shows the "Investment contribution" chip on linked rows.
   - All strings go through `t()` (en/pl), and the page works at phone
     width.
6. **Everything else a new model touches:**
   - `data_service`: the export/import registry and `_CLEARED_MODELS`.
   - `dedupe_service`: a merged duplicate carries its contribution link to
     the keeper, as it does `gift_id`.
   - A seeder (`seed-updater`) with Polish example data: an ETF, a Polish
     savings bond and one valuation.
7. **BDD:** KAL-INV-001..004 move to `@automated`, covered by tests that use
   the scenario literals: 10 × 420.00 = 4200.00; price 450.00 → value
   4500.00 and gain +300.00; 20000.00 + 4500.00 = 24500.00; a 1000.00
   transfer.

## Not in scope

- Market-data or price feeds, and scheduled revaluation.
- Selling units, realised gains, dividends, fees and taxes (Belka). These
  are a follow-up plan. Until then a sale is modelled by editing or deleting
  purchases.
- An `InvestmentAccount` / brokerage `AccountType`, and import of broker
  statements.
- Excluding contribution rows from spending and cash-flow reports. Their
  current treatment stays, and a chore is logged if it reads wrong.
- Forecasting holdings with Prophet.

## Acceptance criteria

- `uv run pytest tests/unit/services/test_investment_service.py -q`
- `uv run pytest tests/integration/test_investments.py tests/integration/test_net_worth_split.py -q`
- `uv run pytest tests/integration/test_investments_api.py -q`
- `for n in 001 002 003 004; do grep -q "KAL-INV-$n @automated" docs/bdd.md || exit 1; done`
- `grep -rlE "Covers:.*KAL-INV-00[1-4]" tests/integration tests/e2e | grep -q .`
- `uv run python scripts/spec_coverage.py`
- `test -f docs/adr/040-investment-holdings.md`
- `grep -q "holdings" docs/privacy.md`
- `KALETA_DEBUG=true uv run alembic heads | grep -c head | grep -qx 1`
- `./scripts/verify.sh --e2e`

## Touchpoints

- New files:
  - src/kaleta/models/holding.py
  - src/kaleta/schemas/holding.py
  - src/kaleta/services/investment_service.py
  - src/kaleta/api/v1/holdings.py
  - src/kaleta/views/investments.py
  - src/kaleta/seeders/investments.py
  - one revision under alembic/versions/
- Changed: src/kaleta/models/__init__.py and src/kaleta/services/__init__.py.
- src/kaleta/services/net_worth_service.py,
  src/kaleta/schemas/analysis.py, src/kaleta/api/v1/net_worth.py,
  src/kaleta/views/net_worth.py
- src/kaleta/services/data_service.py, src/kaleta/services/dedupe_service.py
- src/kaleta/views/layout.py (nav), the ledger row view under
  src/kaleta/views/transactions/, src/kaleta/main.py (routes)
- src/kaleta/i18n/en.json, src/kaleta/i18n/pl.json (minimal diff)
- Tests: tests/unit/services/test_investment_service.py,
  tests/integration/test_investments.py,
  tests/integration/test_investments_api.py, tests/e2e/test_investments.py
- docs/bdd.md, docs/adr/040-investment-holdings.md, docs/architecture.md
  (ADR index), docs/privacy.md

## Open questions

- Is "Insight" the right nav group, or should investments sit with Accounts
  in Setup? Default: Insight, next to Net worth.
- Should archived holdings still count in net worth? Default: no. Archive
  means "I no longer hold this", and its history stays visible on the page.

## Implementation notes

- **Open questions resolved with their defaults.** Investments sit in the
  "Insight" nav group, right after Net worth. An archived holding leaves
  net worth and stays on the page.
- **The contribution flag is a column property, not a stored column.**
  `Transaction.investment_contribution` is an `EXISTS` on
  `holding_purchases.transaction_id`. It is attached in
  `models/holding.py`, because `models/transaction.py` must not import that
  module, and declared under `TYPE_CHECKING` in `Transaction` for mypy.
  - Ledger rows (`build_table_row`) and `TransactionResponse` read it. An
    unloaded value on a transient row is coerced to `False`.
  - Planned rows carry `investment_contribution: False`, so the row-shape
    parity test (KAL-PLN-023) holds.
  - Link, unlink and delete call `_forget_contribution_flags`, which
    expires the flag on rows the session already holds. Otherwise a later
    read in the same session would show the old value. `list()` / `get()`
    use `populate_existing` for the same reason.
- **The double count is refused in the service.** An outgoing transfer
  leg with `linked_transaction_id` set landed on a tracked account, so
  linking it is refused with `errors.investment.transfer_lands_on_tracked_account`.
  The link picker (`contribution_candidates`) does not offer such legs.
- **Net-worth history.** Each month prices holdings at
  `min(month end, today)` from purchases and valuations up to that day. To
  match how accounts are converted, the FX rate is today's.
- **Bar and page.** The balance-sheet bar shows the investments segment
  (`k-split--invest`, accent-light) only when holdings exist, so artboard
  `3b`'s three-part bar is unchanged without them. The Net worth page lists
  holdings read-only under the physical assets card and links to
  `/investments`. The plan names no artboard for the Investments page, so
  it reuses the existing card, figure and dialog styles.
- **Wiring outside the touchpoint list, needed by the new tables:**
  - `tests/backup_helpers.py` seeds one row of each new table. The backup
    round-trip test requires every table to be filled.
  - `tests/unit/seeders/test_registry.py` maps the new seeder.
  - `src/kaleta/views/theme.py` got two CSS rules.
  - `src/kaleta/views/components/transaction_table.py` renders the chip.
  - `src/kaleta/services/planned_transaction_service.py` got the row key.
  - `src/kaleta/api/v1/__init__.py` registers the router.
  - `docs/adr/035-*` notes that ADR-40 applies its encryption rule.
- **Seeder written by hand**, not through `seed-updater`. It is one small
  file in the shape of `AssetsSeeder`.
- **E2e for KAL-INV-003** checks the investments total and breakdown on the
  Net worth page, but not the 24500.00 headline: the shared e2e database
  holds other tests' accounts. The headline literal is pinned by
  `tests/integration/test_investments.py` and `test_investments_api.py`.
- **Migration** `0ab8cc4436ca` was made by `migration-creator`. On a scratch
  database, upgrade, `alembic check`, downgrade/upgrade and a single head
  were all verified.
- **The link picker shows each amount in its account's currency.** This was
  found by `i18n-verifier`.
- **First review round (2026-12-10).** The critic flagged three things,
  all fixed:
  - **Q-VIEW-LOGIC:** the page summed totals itself. The sums moved to
    `InvestmentService.totals_by_currency`, which has unit tests.
  - **Q-SERVICE-TEST:** the foreign-currency paths of the net-worth bucket
    had no tests. Two were added, one with a known EUR rate and one with an
    unknown USD rate. The unused `contribution_ids` was removed.
  - **Q-KAL-SCENARIO:** two behaviours had no scenario. KAL-INV-006 now
    covers refusing a transfer that landed on a tracked account, and
    KAL-INV-007 covers an archived holding leaving net worth. Both are
    `@automated`.
  - The cross-family sample could not run, because the local model
    endpoint (`localhost:8888/v1`) answered 404. The change touches
    `alembic/*`, so it is high risk, and the profile requires that sample.
- **Cost of the column property, measured.** In one `verify.sh` run,
  `test_wizard_action_service.py::TestPerformance` (budget 200 ms) failed
  while the GPU was 97% busy and the fast tier took 97 s instead of 34 s.
  Five runs each, with and without the property, gave 31–42 ms and
  26–35 ms. That is a few milliseconds over 1000 transactions, far under
  the budget, so the failure came from machine load, not the change. The
  budget was left as it is.
- **Second review round.** One of two samples asked for a scenario covering
  how purchases are kept up to date. KAL-INV-008 was added and is
  `@automated`. It covers adding a purchase (cost basis 6200.00),
  unlinking a payment and deleting a purchase.
- **Cross-family sample: setup only.** On `localhost:8888`, `GET
  /v1/models` answers 401 without a key. The critic reports that as
  unavailable. Running the sample needs the owner's
  `KALETA_CROSS_REVIEW_API_KEY` (or `KALETA_CROSS_REVIEW=0`) in the shell
  that runs the gate. That is owner configuration, so the agent did not set
  it.
- **Third review round.** One sample asked for a scenario on deleting a
  holding. KAL-INV-009 was added and is `@automated`, covered by
  `test_deleting_a_holding_keeps_the_ledger_row`.
- **Why `# type: ignore[assignment]` sits at `models/holding.py:110`.**
  Attaching the column property assigns a `ColumnProperty` to the attribute
  that `Transaction` declares as `bool` under `TYPE_CHECKING`. SQLAlchemy
  turns it into an instrumented `bool` at mapping time, but mypy sees a type
  mismatch. The type stays real: readers get `bool`, not `Any`. The ignore
  is scoped to that single error code (rule 10).
- **Cross-family sample.** Run with the owner's Unsloth Studio key from the
  keychain (`sekret exec KALETA_CROSS_REVIEW_API_KEY=unsloth/api`) and
  `KALETA_CROSS_REVIEW_MODEL=unsloth/Qwen4-35B-A3B-GGUF`, as the owner asked
  on 2026-12-10. All three samples came back clean. This setup has its own
  critic hash (`4dbb0c4ed81b5f0f`), which is not calibrated yet.

## Implementation

Landed on 2026-12-11 (PR #476).

| SHA | Author | Date | Message |
|---|---|---|---|
| `be8b2f29` | Dawid Adamski | 2026-12-11 | Merge pull request #476 from DawidAdamski/plan/investment-tracking |

**Files changed:**
- alembic/versions/0ab8cc4436ca_investment_holdings.py
- docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md
- docs/adr/040-investment-holdings.md
- docs/architecture.md
- docs/bdd.md
- docs/harness/runs/investment-tracking.jsonl
- docs/plans/investment-tracking.md
- docs/privacy.md
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/holdings.py
- src/kaleta/api/v1/net_worth.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/models/__init__.py
- src/kaleta/models/holding.py
- src/kaleta/models/transaction.py
- src/kaleta/schemas/analysis.py
- src/kaleta/schemas/holding.py
- src/kaleta/schemas/transaction.py
- src/kaleta/seeders/__init__.py
- src/kaleta/seeders/investments.py
- src/kaleta/services/__init__.py
- src/kaleta/services/data_service.py
- src/kaleta/services/dedupe_service.py
- src/kaleta/services/investment_service.py
- src/kaleta/services/net_worth_service.py
- src/kaleta/services/planned_transaction_service.py
- src/kaleta/services/transaction_service.py
- src/kaleta/views/components/transaction_table.py
- src/kaleta/views/investments.py
- src/kaleta/views/layout.py
- src/kaleta/views/net_worth.py
- src/kaleta/views/theme.py
- tests/backup_helpers.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_investments.py
- tests/integration/test_dedupe_merge_links.py
- tests/integration/test_investments.py
- tests/integration/test_investments_api.py
- tests/unit/seeders/test_registry.py
- tests/unit/services/test_investment_service.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
