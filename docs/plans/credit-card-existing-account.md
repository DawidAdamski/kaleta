---
plan_id: credit-card-existing-account
title: A credit card profile can be attached to an existing credit account
area: credit
effort: medium
status: draft
roadmap_ref: ../roadmap.md
---

# A credit card profile can be attached to an existing credit account

## Intent

The Credit page shows only accounts that have a `CreditCardProfile`, and the
only way to make one is "New card", which always creates a new, empty CREDIT
account (`views/credit.py`, `_save_card` → `AccountService.create`). A user
whose card already exists as an account with imported transactions cannot
attach the profile to it. The card on the Credit page then stays at
0.00 owed and 0 % utilization forever, while the real debt sits on the other
account (and shows up as Liabilities on Net Worth).

Seen on a self-hosted 0.12.0 instance (2026-12-17, read-only queries): one
CREDIT account with several hundred transactions and no profile, and a second CREDIT
account made by "New card" with 0 transactions and a profile.

## Scope

- The "New card" dialog gets a choice: **use an existing credit account**
  (a select of CREDIT accounts that have no card profile yet) or **create a
  new account** (today's behaviour, with name and current balance). With an
  existing account chosen, the name and balance fields are hidden and no
  account is created; only the profile is.
- The same choice through the API, if the API has a card-create route
  (check `src/kaleta/api/v1/`); a profile for an account that already has
  one is a `ConflictError`, for a non-CREDIT account a `ValidationError`.
- An existing card's profile can be **moved** to another CREDIT account
  without a profile (edit dialog: "Account" select). This is how the user
  fixes the state they are in now: move the profile to the real account,
  then delete the empty one on the Accounts page.
- Not in scope: merging two accounts' transactions; detecting the right
  account automatically; loans (same pattern, separate plan if wanted).

## Acceptance criteria

- `uv run pytest tests/integration -q -k "credit and existing_account"`
- `uv run pytest tests/e2e -q -k "credit_card_existing_account"`
- `grep -q "KAL-CRD-009" docs/bdd.md`
- `grep -q "KAL-CRD-010" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD (reserved ids)

- KAL-CRD-009: Given a CREDIT account with expenses and no card profile,
  when I add a card choosing that account, then the Credit page shows the
  account's amount owed and utilization, and no new account exists.
- KAL-CRD-010: Given a card whose profile sits on an empty account, when I
  move the profile to the account with the transactions, then the card shows
  that account's amount owed.

## Touchpoints

- `src/kaleta/views/credit.py` (new-card dialog, card edit)
- `src/kaleta/services/credit_service.py` (`create_card` guard, new
  `move_card`, a query for CREDIT accounts without a profile)
- `src/kaleta/schemas/credit*.py`
- `src/kaleta/api/v1/` credit routes, if they exist
- `src/kaleta/i18n/en.json`, `pl.json` (minimal diff)
- `docs/bdd.md`

## Open questions

- Should "use an existing account" be the default when at least one
  unprofiled CREDIT account exists? Proposed: yes.

## Implementation notes

## Implementation (filled by plan-archiver)
