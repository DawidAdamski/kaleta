---
plan_id: spa-screen-payees
title: Port the payees screen
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the payees screen

Parent: [spa-screens-ledger](spa-screens-ledger.md). Needs
[spa-api-payees](archive/spa-api-payees.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md).

## Intent

The first screen with a table. It sets the pattern for a table, inline editing,
selection and merging, and tells whether the large screens are worth porting. No other
screen starts before it is merged.

## Scope

- `/payees` as a page of the SPA, following
  [porting-a-screen](../architecture/porting-a-screen.md): the table with sorting,
  selection and a row that opens to its identities; the add and edit form; the delete
  question; merging a selection; the look-alike suggestions.
- The table shows all payees, as today, and stays quick with 1,000 of them.
- Reusable parts where the next screens need them: the table, the row that opens, the
  inline text editor and the merge suggestion, which `/housekeeping` will use.
- KAL-PAY-001 to 010 are automated, on the NiceGUI page first where it does what the
  scenario says.
- `views/payees.py` is deleted. `views/components/payee_merge.py` stays while
  `views/housekeeping.py` uses it.
- `_navigated` in `tests/e2e/test_navigation.py` learns about a click from one SPA page
  to another.
- `IconPicker` and `ColorField` are not touched: this screen does not use them.
- The porting guide gains the patterns, and every place where it was wrong or silent.

Not in scope: new features, a new look, other screens. A small improvement the port
cannot avoid is listed in the notes for the owner.

## Acceptance criteria

- `test ! -e src/kaleta/views/payees.py`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` The owner clicked through the page on example data.

## Measured, and recorded in the notes

- First and repeat visit, NiceGUI against SPA, with 40 and with 1,000 payees.
- Opening a row, and sorting, with 1,000 payees.
- The time of `verify.sh --e2e` before and after.
- What the port cost: lines written and deleted, and what took longest.

## BDD

- KAL-PAY-001 to 010, KAL-PID-001, 002, 004, 008 and 013, KAL-TXN-011, KAL-UIX-006 and
  012 keep their meaning.

## Touchpoints

- `web/src/`, `src/kaleta/spa.py`, `src/kaleta/main.py`, `src/kaleta/views/payees.py`,
  `tests/e2e/`, `docs/bdd.md`, `docs/architecture/`

## Open questions

- An error code that needs an action instead of a toast (`last_identity`). Default: a
  call can name the codes it handles itself; the shared handler leaves those alone.

## Implementation notes

(filled in as work progresses)
