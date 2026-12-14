---
plan_id: dialog-enter-submits
title: Enter saves a dialog
area: ux
effort: small
status: archived
archived_at: 2026-12-14
roadmap_ref: ../../roadmap.md#ux
---

# Enter saves a dialog

## Intent
In twelve add and edit dialogs Enter is meant to save and does nothing: the handler is a
`ui.keyboard`, which ignores keys while a field has the focus, and in a dialog a field
always has it. Keyboard entry is what the product promises its users
(`.ai/prd.md`, success criteria). Finding F15 of the
[audit](../../ux/modern-web-audit.md); it was a line in the chore inbox.

## Scope
1. In each dialog below, put the fields and the button row inside `submit_form` (from
   [auth-forms-autofill](auth-forms-autofill.md)), make the saving button `type=submit`
   without `on_click`, and delete the `ui.keyboard`. Cancel stays a plain button.

   | File | Dialogs |
   |---|---|
   | `categories.py` | add, edit |
   | `accounts.py` | add, edit |
   | `institutions.py` | add, edit |
   | `tags.py` | add and edit (one dialog) |
   | `payees.py` | add and edit (one dialog) |
   | `planned_transactions.py` | add and edit (one dialog) |
   | `budget_plan/dialogs.py` | cell, monthly, yearly |

2. Escape needs no code: Quasar closes a dialog that is not `persistent`, and none of
   these is.
3. Every other button inside such a form (icon and colour pickers) must be
   `type=button`, which is Quasar's default; check it in the rendered page.
4. Enter in a text area keeps adding a line, and Enter in an open drop-down keeps choosing
   the option. Both are the browser's and Quasar's own behaviour.

Not in scope: the transaction dialogs, which have their own Enter and Ctrl+Enter handling;
delete confirmations, where Enter must not delete; gifts, which already saves on Enter.

## Acceptance criteria

- `uv run pytest tests/e2e/test_dialog_enter.py -q`
- `uv run pytest tests/e2e/test_categories_add.py tests/e2e/test_institutions.py tests/e2e/test_budget_plan.py tests/e2e/test_planned_transactions.py -q`
- `uv run python scripts/spec_coverage.py`

Tests to write:

- E2e KAL-UIX-006, for categories and for the budget plan's cell: fill the field and press
  Enter; the dialog closes and the value is saved **once**.
- Same file: in the planned-transaction dialog, open a drop-down and press Enter on an
  option; the option is chosen and the dialog is still open.

## BDD
KAL-UIX-006 "Enter saves the dialog I am typing in", under "Interaction feedback".

## Touchpoints
Depends on: [auth-forms-autofill](auth-forms-autofill.md) (the form component); stop if it
is not merged. The seven view files above, `tests/e2e/test_dialog_enter.py` (new),
`docs/bdd.md`, `docs/plans/chores.md` (tick the entry).

## Open questions
None.

## Implementation notes

- All twelve dialogs use `submit_form`. The title stays outside the form. The form takes the
  card's alignment (`items-start`) and, in the three dialogs whose card has `gap-3`, its gap.
  Pictures of the twelve dialogs before and after: the same size and no changed pixel.
- **Numbers are rounded on save.** `ui.number` applies `min`, `precision` and `format` when it
  loses the focus. A click on Save took the focus away; Enter does not, so "12.346" reached the
  schema, which refuses a third decimal: the save failed and the dialog stayed open. The save
  handlers of the budget, planned and new-account dialogs call `sanitize()` first. Editing an
  account needs nothing: `AccountService.edited_balance` rounds.
- **Holding Enter** saves once: Quasar swallows the repeated keys until the key is released.
  Nothing was added for it; a test pins it.
- `interval_input` in the planned dialog is sanitised for the same reason (minimum 1).
- The save handlers now stand above the fields, because the form needs them. They are moved,
  not changed, apart from the `sanitize()` calls.
- The plan asks for tests of three dialogs; `test_dialog_enter.py` also covers the others, except
  editing a tag, payee or planned payment, which share the dialog with adding.
- The new e2e file deletes its categories. Left behind, they sort before "Food …" and push the
  categories of `tests/e2e/test_transactions.py` out of the rendered part of the drop-down.

## Implementation

Landed on 2026-12-14 (PR #504).

| SHA | Author | Date | Message |
|---|---|---|---|
| `c3803ca9` | Dawid Adamski | 2026-12-14 | Merge pull request #504 from DawidAdamski/plan/dialog-enter-submits |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/dialog-enter-submits.jsonl
- docs/plans/chores.md
- docs/plans/dialog-enter-submits.md
- src/kaleta/views/accounts.py
- src/kaleta/views/budget_plan/dialogs.py
- src/kaleta/views/categories.py
- src/kaleta/views/institutions.py
- src/kaleta/views/payees.py
- src/kaleta/views/planned_transactions.py
- src/kaleta/views/tags.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_dialog_enter.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
