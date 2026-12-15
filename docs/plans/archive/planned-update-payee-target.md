---
plan_id: planned-update-payee-target
title: Planned transactions — edit payee and target account after creation
area: api, planned, ui
effort: small
status: archived
archived_at: 2026-12-15
roadmap_ref: ../../roadmap.md#payment-calendar
---

# Planned transactions — edit payee and target account after creation

## Intent
`PlannedTransactionCreate` accepts `payee_id` and `target_account_id`, but
`PlannedTransactionUpdate` has neither, so `PUT /planned-transactions/{id}` silently ignores
them (200, value unchanged) and the edit dialog has no payee field at all. The only way to
set a payee on an existing plan is delete + recreate, which changes its id and drops the
`planned_transaction_id` links of transactions already matched to it.
Found 16.11.2026: every plan of a real user has `payee_id = null`, although each bank
standing order maps 1:1 to an existing payee (utility, insurer, landlord, …).
The same gap blocks turning one-leg own-account transfers (to savings sub-accounts)
into two-leg transfers with `target_account_id`.

## Scope
- Add `payee_id: int | None` and `target_account_id: int | None` to
  `PlannedTransactionUpdate`; validate them in `PlannedTransactionService.update` the same
  way `create` does (`_check_references`: unknown payee → 422 `unknown_payee`, target must
  differ from `account_id`, target only for `type=transfer`).
- Explicit `null` clears both (they are nullable, so keep them out of `_NOT_NULL_FIELDS`).
- Unknown fields in the PUT body return 422 instead of being ignored
  (`model_config = ConfigDict(extra="forbid")` on the update schema), so the next silent
  no-op is caught by clients.
- UI: payee select (searchable, same component as the transaction dialog) and "to account"
  select for transfers in the planned dialog (`views/transactions/planned_dialog.py`).
- Out of scope: auto-filling payee from matched transactions (see
  `payment-calendar-accuracy`).

## Acceptance criteria
- Unit: PUT with an existing `payee_id` stores it; PUT with `payee_id=null` clears it; unknown id
  → 422 `unknown_payee`.
- Unit: PUT `target_account_id` on an expense plan → 422; on a transfer plan → stored, and
  posting the occurrence creates two linked legs.
- Unit: PUT with an unknown field (`{"foo": 1}`) → 422.
- `uv run pytest tests/unit/services/test_planned_transaction_service.py tests/integration/test_api_planned.py -q`
- E2E: edit a planned transaction, pick a payee, save, reopen — payee shown.

## Implementation notes
- **Test path corrected.** The criterion named `tests/integration/api/test_planned_api.py`,
  which does not exist; the planned API tests live in `tests/integration/test_api_planned.py`.
  The command now names that file.
- **Edit dialog.** `views/transactions/planned_dialog.py` is the read-only dialog behind an
  upcoming ledger row. The add/edit form is in `views/planned_transactions.py`, so the
  payee and "To Account" selects went there.
- **Payee component.** The dialog uses `build_payee_select` / `split_payee_value` from
  `views/transactions/payee_field.py`, the same combobox as the transaction dialogs. A
  typed new name goes through `PayeeService.match_or_create_from_name` in the same session
  as the plan, so a refused plan leaves no stray payee.
- **Edits keep what they do not change.** The dialog builds every field and sends it to the
  update, so once the update accepts payee and target, a dialog without those fields would
  have cleared them on every save (a standing order would lose its target account).
  `_open_edit` now fills both, and `KAL-PLN-030` covers a transfer keeping its target.
- **Target rules on update.** `create()` checks only that the target account exists, not
  that the plan is a transfer or that the target differs from the account, although the
  Scope says "the same way `create` does". Update enforces both rules
  (`target_requires_transfer`, `target_is_source`) against the plan as it will be after the
  change, so turning a transfer with a target into an expense is refused too. The missing
  rules on create went to `docs/plans/chores.md`.
- **Save errors.** The dialog's save had no error handling; a `KaletaError` from the
  service now shows the standard toast (`notify_kaleta_error`) and the dialog stays open.
- **E2E locators.** The new fields broke e2e locators that matched a select by any text in
  it ("To Account" contains "Account", the payee hint contains "Type"). Added
  `labelled_select` in `tests/e2e/ledger.py`, which matches the field label exactly, and
  used it in the planned-dialog tests.
- **Gate attempt 1.** The gate's `verify.sh --e2e` failed on
  `test_csv_import.py::test_wise_qif_currency_from_name_blocks_the_wrong_account` (CSV
  import, untouched here); my own run before it passed 348/348, and the test passes 3/3 on
  its own. Its rerun cannot pass because its seed is not idempotent (409); filed in
  `chores.md`.

## Implementation

Landed on 2026-12-15 (PR #523).

| SHA | Author | Date | Message |
|---|---|---|---|
| `a89da6b9` | Dawid Adamski | 2026-12-15 | Merge pull request #523 from DawidAdamski/plan/planned-update-payee-target |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/planned-update-payee-target.jsonl
- docs/plans/chores.md
- docs/plans/planned-update-payee-target.md
- src/kaleta/schemas/planned_transaction.py
- src/kaleta/services/planned_transaction_service.py
- src/kaleta/views/planned_transactions.py
- tests/e2e/ledger.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_planned_category_by_type.py
- tests/e2e/test_planned_payee_target.py
- tests/e2e/test_planned_transactions.py
- tests/integration/test_api_planned.py
- tests/unit/services/test_planned_transaction_service.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
