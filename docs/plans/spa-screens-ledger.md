---
plan_id: spa-screens-ledger
title: Port the ledger screens
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the ledger screens

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

The screens where people record and tidy what happened. They are used most, and the other groups reuse their parts: the transaction table, the pickers and the amount field.

This is a parent plan: one `spa-screen-<name>` plan and one pull request per
screen, following `docs/architecture/porting-a-screen.md`. The inventory may
merge or drop entries.

The five screens of the Setup menu that are left, accounts, institutions, categories,
rules and housekeeping, share one plan and one pull request:
[spa-ledger-setup](archive/spa-ledger-setup.md). The owner asked for fewer pull requests.
Transactions follow alone.

## Screens

- Accounts (`accounts.py`), institutions (`institutions.py`)
- Categories (`categories.py`), payees (`payees.py`), rules (`rules.py`)
- Housekeeping (`housekeeping.py`)
- Transactions (`transactions/`), last: list, filters, add and edit dialogs, splits

## Points to watch

- `build_add_dialog` and `build_edit_dialog` in `transactions/` hold form rules. Decide per rule whether it is validation (schema) or behaviour (service).
- The edit dialog always sends `expected_updated_at`; the API treats it as
  optional. The SPA must send it, or two people overwrite each other silently.
- Transactions need server-side paging and filtering, and a list that stays fast with tens of thousands of rows.
- Enter submits a dialog today (KAL-UIX-006). Keep it.

## Scope

- In: the screens above, the rules they hide moved into services, the old views
  deleted, their end-to-end tests ported.
- Not in scope: new features, a new look, screens of other groups.

## Acceptance criteria

- `test ! -e src/kaleta/views/accounts.py`
- `test ! -e src/kaleta/views/categories.py`
- `test ! -e src/kaleta/views/payees.py`
- `test ! -e src/kaleta/views/transactions`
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
