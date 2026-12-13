---
plan_id: investments-api-gaps
title: Investments API — totals per currency, contribution candidates, correcting a price
area: api, net-worth
effort: small
status: archived
archived_at: 2026-12-13
depends_on: investment-tracking (archived 2026-12-11)
roadmap_ref: ../../roadmap.md#q4-2026-open-source-launch
---

# Investments API — totals per currency, contribution candidates, correcting a price

## Intent
`/api/v1/holdings` (ADR-40, plan `investment-tracking`) covers holdings,
purchases, setting a price and linking a contribution. Three things the
Investments page does, or a user needs, have no API:

1. **Totals per currency.** The page's summary row comes from
   `InvestmentService.totals_by_currency`. An API client must re-implement it
   from the list, including its rules (archived holdings left out, currencies
   never summed together).
2. **Contribution candidates.** The link picker offers
   `InvestmentService.contribution_candidates`: recent outflows no purchase
   points at yet. A client calling `PUT /holdings/purchases/{id}/contribution`
   has to guess which rows the service will accept, and learns only from a
   409/422.
3. **Correcting or deleting a price.** A wrong price cannot be corrected by
   id, and a price cannot be removed at all: `POST /holdings/{id}/valuations`
   only adds or overwrites the price on its own day. The service has no method
   for either.

Expose the first two over the existing service, and add the third to the
service and the API. No change to how figures are computed.

Drafted with the Elephant-Goldfish method: three fresh-context reviewers
(codebase details, implementation readiness, design); their findings are
folded in below.

## What the code does today (grounding)
- `src/kaleta/api/v1/holdings.py`, `prefix="/holdings"`, `tags=["Investments"]`,
  included in `api/v1/__init__.py` with `dependencies=[Depends(require_api_auth)]`.
  Routes, in declaration order: `GET /`, `POST /`, `GET /{holding_id}`,
  `PATCH /{holding_id}`, `DELETE /{holding_id}`, `POST /{holding_id}/purchases`,
  `PATCH /purchases/{purchase_id}`, `DELETE /purchases/{purchase_id}`,
  `POST /{holding_id}/valuations`, `PUT /purchases/{purchase_id}/contribution`,
  `DELETE /purchases/{purchase_id}/contribution`. OpenAPI error docs use
  module-level dicts (`_HOLDING_404`, `_PURCHASE_404`, `_LINK_ERRORS`).
- **Valuations are already readable.** `HoldingSnapshotResponse.valuations` lists
  every price of the holding (`ValuationResponse`: `id`, `holding_id`,
  `valued_on`, `unit_price`), ordered by `valued_on` through the relationship's
  `order_by`. So a client has the `id` it needs to correct one.
- `HoldingValuation` has `UniqueConstraint("holding_id", "valued_on",
  name="uq_holding_valuations_day")`. `set_valuation` relies on it: a second
  price on the same day replaces the first.
- `HoldingPosition.on(as_of, purchases, valuations)` takes the latest price on
  or before `as_of`; with none, the last purchase's price; with no purchase, 0.
  Deleting a holding's only price therefore falls back to the purchase price,
  which is what the page shows before the first price is set.
- `InvestmentService.totals_by_currency(snapshots)` is a static method over
  `HoldingSnapshot`s; it drops archived holdings and returns `CurrencyTotals`
  dataclasses (`currency`, `value`, `cost_basis`, and `gain` as a property)
  ordered by currency. `snapshots(as_of, include_archived=True)` feeds it. The
  view uses it at `views/investments.py:113`.
- `InvestmentService.contribution_candidates(limit=50)` returns
  `list[Transaction]` with only `account` eager-loaded: expenses, and outgoing
  transfer legs whose `linked_transaction_id IS NULL`, not already linked to a
  purchase, newest first. A transfer between two of the user's accounts
  (`POST /api/v1/transactions/transfers`) links both legs, so neither leg is a
  candidate (service test `test_a_transfer_that_landed_on_a_tracked_account_cannot_pay` shows it).
- **`TransactionResponse` cannot be built from those rows.** It reads `payee`
  (for `payee_name`) and `splits`, both lazy relationships the query does not
  load; on an `AsyncSession` that raises `MissingGreenlet`, a 500.
- **Precedent for a picker endpoint:** `GET /personal-loans/link-candidates`
  returns `list[LoanLinkCandidate]` (`id`, `date`, `amount`, `description`,
  `account_name`), `limit: int = Query(200, ge=1, le=500)`.
- **Precedent for totals:** `GET /personal-loans/totals`.
- `update_purchase` applies `data.model_dump(exclude_unset=True)`, skips `None`
  values, commits and refreshes.
- `ConflictError` → 409, `NotFoundError` → 404 (`api/errors.py`).
- Errors: `errors.investment.*` keys exist for holding, purchase and
  transaction not found, and the link refusals. There is no valuation key yet.
- `HoldingCreate` has no `archived` field: a holding is archived with
  `PATCH /holdings/{id}` `{"archived": true}`.

## Decisions
- **PATCH re-prices only; it does not move a price to another day.** A price
  on the wrong day is corrected with `DELETE` then `POST`. Reason: `POST`
  silently replaces a price on a taken day while a moving `PATCH` would have
  to answer 409, two rules for one resource; and the check-then-write would
  race into a 500 (`IntegrityError`) under two concurrent writes. The worst
  case of delete-then-post is a moment where the holding falls back to an
  older price.
- **Candidates get their own slim shape**, `ContributionCandidate`, like
  `LoanLinkCandidate`, plus `type` and the account's `currency` (a client needs
  it to see when the paying account and the holding differ). No change to
  `contribution_candidates`; the route maps the rows field by field. Fewer
  decrypted fields per row, no lazy loads.
- **Totals stay under `/holdings`**, not `/net-worth`: net worth converts into
  one currency and already has `total_investments`; per-currency, unconverted
  totals are an investments concern.

## Scope
Service (`src/kaleta/services/investment_service.py`, section `# ── valuations`):
- `get_valuation(valuation_id) -> HoldingValuation`: `session.get`, else
  `NotFoundError(f"Price {valuation_id} not found",
  message_key="errors.investment.valuation_not_found",
  params={"valuation_id": valuation_id})`, like `get_purchase`.
- `update_valuation(valuation_id, data: ValuationUpdate) -> HoldingValuation`:
  sets `unit_price`, commits, refreshes, returns.
- `delete_valuation(valuation_id) -> None`: `get_valuation`, delete, commit.

Schemas (`src/kaleta/schemas/holding.py`, each added to `__all__`):
- `ValuationUpdate`: `unit_price: Decimal = Field(..., ge=0, max_digits=18,
  decimal_places=6)` — required; a missing or `null` price is 422.
- `CurrencyTotalsResponse`: `model_config = ConfigDict(from_attributes=True)`;
  `currency: str`, `value: Decimal`, `cost_basis: Decimal`, `gain: Decimal`
  (validated from the `CurrencyTotals` dataclass, whose `gain` is a property).
- `ContributionCandidate`: `id: int`, `date: datetime.date`,
  `type: TransactionType`, `amount: Decimal`, `description: str`,
  `account_name: str`, `currency: str` (the account's). `TransactionType` is
  imported from `kaleta.models.transaction` as `InstrumentKind` is imported
  from `kaleta.models.holding` in the same module.

API (`src/kaleta/api/v1/holdings.py`):
- `GET /holdings/totals?as_of=` → `list[CurrencyTotalsResponse]`,
  `as_of: date | None = Query(None)` defaulting to today as on `GET /holdings/`;
  body: `InvestmentService.totals_by_currency(await svc.snapshots(day))`.
- `GET /holdings/contribution-candidates?limit=` →
  `list[ContributionCandidate]`, `limit: int = Query(50, ge=1, le=200)`; each
  row built from the `Transaction` and its loaded `account`
  (`account.name`, `account.currency`).
- `PATCH /holdings/valuations/{valuation_id}` → `ValuationResponse`,
  `responses=_VALUATION_404` (404 unknown; 422 from validation).
- `DELETE /holdings/valuations/{valuation_id}` → 204,
  `responses=_VALUATION_404`.
- New module dict `_VALUATION_404 = {404: {"description": "Price not found"}}`.
- **Route order:** the two new `GET` routes are declared **before**
  `GET /{holding_id}`. FastAPI would otherwise match `/holdings/totals` as
  `/{holding_id}` and answer 422 from int validation. The `PATCH`/`DELETE
  /valuations/{id}` routes have two segments and cannot clash with
  `/{holding_id}`.

i18n (`en.json` / `pl.json`, `errors.investment`, minimal diff — only this key
added):
- en `"valuation_not_found": "Price {valuation_id} not found"`
- pl `"valuation_not_found": "Nie znaleziono ceny {valuation_id}"`

Tests — every new test has a `"""Covers: KAL-API-02x"""` docstring and uses the
scenario's literals (Working Agreement §11); purchases and prices dated today
unless the scenario says otherwise:
- `tests/integration/test_investments_api.py`:
  - one test per scenario below (KAL-API-020, 021, 022);
  - `GET /api/v1/holdings/totals` without credentials is 401, using the
    `api_client_unauth` fixture (as in `test_api_forecast.py`), docstring
    `Covers: KAL-API-020`.
- `tests/integration/test_investments.py` (service, `Covers: KAL-API-022`):
  - re-pricing the 460.00 price to 440.00 gives `value == Decimal("4400.00")`;
  - deleting both prices gives `value == Decimal("4200.00")`;
  - `get_valuation(999999)` raises `NotFoundError` with
    `message_key == "errors.investment.valuation_not_found"`.

Docs:
- `docs/bdd.md`: paste the three scenarios below after KAL-API-019.
- `docs/plans/chores.md`: add
  `- [ ] **Investments page: correct or delete a price.** The API has PATCH/DELETE /holdings/valuations/{id} (plan investments-api-gaps); the page only sets a price and shows no price history. Found 2026-12-13 in plan investments-api-gaps.`

### Scenarios (paste into `docs/bdd.md`, the API feature block, after KAL-API-019)

```gherkin
  KAL-API-020 @automated
  Scenario: Read investment totals per currency through the API
    Given a valid API bearer token
    And a holding "V80A" in PLN of 10 units bought at 420.00 and priced at 450.00, all dated today
    And a holding "VWCE" in EUR of 2 units bought at 100.00 today
    And a holding "OLD1" in PLN of 1 unit bought at 50.00 today, then archived
    When I GET /api/v1/holdings/totals
    Then the response is 200 with two rows, "EUR" first, then "PLN"
    And the EUR row reads value 200.00, cost_basis 200.00, gain 0.00
    And the PLN row reads value 4500.00, cost_basis 4200.00, gain 300.00
    And without credentials the response is 401

  KAL-API-021 @automated
  Scenario: List the ledger rows that can pay for a purchase
    Given a valid API bearer token
    And on one PLN account with an expense category: a 420.00 expense,
      a 300.00 expense linked to a purchase of "V80A", and a 50.00 income
    And a 1000.00 transfer from that account to another of my accounts, made through /api/v1/transactions/transfers
    When I GET /api/v1/holdings/contribution-candidates
    Then the response is 200 and lists the 420.00 expense only, with its account's name and currency "PLN"
    And a limit of 0 or 201 is 422

  KAL-API-022 @automated
  Scenario: Correct and delete a holding's price through the API
    Given a valid API bearer token
    And a holding "V80A" of 10 units bought at 420.00 today
    And its price set to 450.00 yesterday and to 460.00 today
    When I PATCH the 460.00 price to 440.00
    Then GET /api/v1/holdings/{id} reads value 4400.00
    When I DELETE both prices
    Then the response is 204 each time and the holding's value reads 4200.00
    And an unknown price id is 404 for PATCH and DELETE
    And a PATCH without unit_price is 422
```

## Out of scope
- **Editing or deleting a price on the Investments page** (chore line above).
- **Moving a price to another day** through PATCH (see Decisions).
- Any change to how value, cost or gain are computed, or to net worth.
- A totals figure converted into one currency.
- An `include_archived` flag on totals: `totals_by_currency` always leaves
  archived holdings out, as net worth and the page do.
- Offering the row already linked to a purchase among the candidates (the
  service lets a purchase be re-linked to its own row; the list hides it, as
  the page's picker does).
- Pagination of candidates beyond `limit`.
- A migration: no model changes. No view changes, so `verify.sh` without
  `--e2e` is the gate.

## Acceptance criteria
- `uv run pytest tests/integration/test_investments_api.py -q`
- `uv run pytest tests/integration/test_investments.py -q`
- `grep -q "KAL-API-020 @automated" docs/bdd.md`
- `grep -q "KAL-API-021 @automated" docs/bdd.md`
- `grep -q "KAL-API-022 @automated" docs/bdd.md`
- `grep -q "Covers: KAL-API-020" tests/integration/test_investments_api.py`
- `grep -q "Covers: KAL-API-021" tests/integration/test_investments_api.py`
- `grep -q "Covers: KAL-API-022" tests/integration/test_investments_api.py`
- `grep -q "def update_valuation" src/kaleta/services/investment_service.py`
- `grep -q "def delete_valuation" src/kaleta/services/investment_service.py`
- `grep -q "Investments page: correct or delete a price" docs/plans/chores.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh`

## Touchpoints
- `src/kaleta/services/investment_service.py`
- `src/kaleta/schemas/holding.py`
- `src/kaleta/api/v1/holdings.py`
- `src/kaleta/i18n/locales/en.json`, `src/kaleta/i18n/locales/pl.json`
- `tests/integration/test_investments_api.py`
- `tests/integration/test_investments.py`
- `docs/bdd.md`
- `docs/plans/chores.md`

## Open questions
1. **Should the Investments page get "correct / delete price" too?** Default:
   no; the chore line records it. The page shows no price history today, so it
   is a view change with its own design and e2e test.
2. **Candidates path:** `/holdings/contribution-candidates` or
   `/holdings/link-candidates` (the personal-loans word)? Default: the former;
   "contribution" is the investments term in ADR-40 and the UI, and it stays off
   `/purchases/{int}`.

## Implementation notes
- **Open questions taken at their defaults.** (1) The Investments page gets no
  "correct / delete price"; the chore line in `docs/plans/chores.md` records it.
  (2) The candidates route is `/holdings/contribution-candidates`.
- **No change to `contribution_candidates`.** The route builds each
  `ContributionCandidate` from the row and its eager-loaded `account`, so no
  lazy relationship is touched.
- **`ValuationUpdate.unit_price` is required.** An empty PATCH body is 422
  (asserted in the KAL-API-022 API test), not a no-op: a price has nothing
  else to change.
- **Route order** is commented in `holdings.py`: `/totals` and
  `/contribution-candidates` sit before `GET /{holding_id}`.
- KAL-API-021's transfer is made through `/api/v1/transactions/transfers`, so
  both legs are linked and neither is a candidate; the 50.00 income checks
  that income is left out.

## Implementation (filled by plan-archiver)

## Implementation

Landed on 2026-12-13 (PR #483).

| SHA | Author | Date | Message |
|---|---|---|---|
| `560965ec` | Dawid Adamski | 2026-12-13 | Merge pull request #483 from DawidAdamski/plan/investments-api-gaps |

**Files changed:**
- docs/bdd.md
- docs/plans/chores.md
- docs/plans/investments-api-gaps.md
- src/kaleta/api/v1/holdings.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/schemas/holding.py
- src/kaleta/services/investment_service.py
- tests/integration/test_investments.py
- tests/integration/test_investments_api.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
