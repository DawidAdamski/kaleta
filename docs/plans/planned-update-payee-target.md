---
plan_id: planned-update-payee-target
title: Planned transactions — edit payee and target account after creation
area: api, planned, ui
effort: small
status: in-progress
roadmap_ref: ../roadmap.md#payment-calendar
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
- `uv run pytest tests/unit/services/test_planned_transaction_service.py tests/integration/api/test_planned_api.py -q`
- E2E: edit a planned transaction, pick a payee, save, reopen — payee shown.
