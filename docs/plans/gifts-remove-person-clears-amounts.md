---
plan_id: gifts-remove-person-clears-amounts
title: Removing a person from the gift grid actually removes them
area: gifts, funds
effort: small
status: draft
roadmap_ref: ../roadmap.md#cross-cutting-principles
---

# Removing a person from the gift grid actually removes them

## Intent
On `/wizard/gifts` the row menu offers „Usuń z siatki” → dialog „Usunąć {name}?” → „Usuń”.
The user expects the person to disappear and their planned amounts to stop counting
toward the irregular fund. Instead nothing visible happens: `archive_person` only sets
`archived = True`, and `GiftService.grid()` deliberately keeps archived people who
still have cells in the shown year (`not p.archived or p.id in used_people`). Every
person in the current year has cells, so after the reload the row is back, unchanged.
`summary()` sums all cells of the year regardless of `archived`, so the person's amounts
also keep inflating the fund's derived "gifts" line (`/reserve-funds/{id}/plan`).
Reported 16.11.2026: removing a person with amounts in the current year did nothing.

The same applies to occasions (`archive_occasion`).

## Scope
- `GiftService.archive_person` / `archive_occasion` (`_archive_lane`) also delete the lane's
  **not-bought** cells in the **current year and all later years** (a cell is bought when a
  transaction has `gift_id` = cell id — reuse `_actuals`). Bought cells and all cells of
  past years stay as history. Deleting a cell unlinks nothing because only not-bought
  cells are deleted.
- After that, `grid()` keeps its current rule: the row still shows in a year only if it
  has a bought cell there (shown as archived/muted), which is now the honest case.
- `summary()` needs no change: the deleted cells no longer count. Add a test that the
  fund's derived gifts line drops by the removed amounts.
- Dialog text (`gifts.archive_body`, pl + en) says what happens:
  „{name} znika z siatki. Niekupione kwoty od {year} zostaną usunięte; kupione prezenty
  i poprzednie lata zostają.” Show the sum being removed, e.g. „(usunie 450 zł z planu)”,
  computed by a new `GiftService.removable_total(lane, year)`.
- Restoring an archived person is out of scope (re-adding the name already works,
  see `test_an_archived_name_can_be_reused`).
- Out of scope: a gifts REST API (separate plan), and which year `summary()` uses for the
  fund (it uses the calendar year, so in November/December the fund is driven by the
  year that is nearly over — worth a separate chore).

## Acceptance criteria
- New unit tests in `tests/unit/services/test_gift_service.py`:
  - archiving a person with not-bought cells in this and next year deletes those cells,
    `grid(this_year)` no longer lists the person;
  - a bought cell (linked transaction) in this year survives, the person still shows in
    that year's grid, the transaction keeps `gift_id`;
  - cells from last year survive untouched;
  - `summary(this_year).yearly_total` drops by exactly the removed not-bought amounts;
  - same three cases for `archive_occasion`.
- Existing `test_archived_person_stays_only_in_years_with_cells` updated to the new rule
  (stays only where a bought cell exists).
- E2E (`tests/e2e/test_gifts.py`): fill a row, „Usuń z siatki” → „Usuń”, the row is gone
  after reload and the year total is lower.
- `uv run pytest tests/unit/services/test_gift_service.py tests/integration/test_gift_grid.py -q`
- `uv run pytest tests/e2e/test_gifts.py -q`

## Notes
- Workaround until shipped: clear the person's amounts in every cell of the current year
  (and next year, if it was already copied), then „Usuń z siatki” — with no cells left the
  row disappears.
- No migration needed; `GiftCell` already cascades on person/occasion delete, but we keep
  the lanes (archived), we only delete cells.
