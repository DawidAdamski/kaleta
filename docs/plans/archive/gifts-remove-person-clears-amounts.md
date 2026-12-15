---
plan_id: gifts-remove-person-clears-amounts
title: Removing a person from the gift grid actually removes them
area: gifts, funds
effort: small
status: archived
archived_at: 2026-12-15
roadmap_ref: ../../roadmap.md#cross-cutting-principles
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

## Implementation notes
- `_archive_lane` deletes the cells and sets `archived` in one commit. Bought is decided by
  `_actuals`, as the plan asks, in the shared `_removable_cells`, so the sum in the dialog
  and the cells deleted come from the same rule.
- `removable_total(kind, lane_id, year)` takes `"person"` or `"occasion"` and an id instead of
  a lane object: the view holds `GiftLaneResponse`, not the ORM row.
- `archive_person` / `archive_occasion` got an optional `from_year` (default: the calendar
  year, like `summary`). The dialog passes the year it showed, so a click just after New Year
  removes what the text promised. Tests pass 2026 so they do not age.
- "This year" is the calendar year, not the year being viewed: removing a person while
  looking at a past year leaves that year as it was.
- The dialog shows the sum without a currency ("450.00"), as every other amount on this page.
  The line is left out when there is nothing to remove.
- "Shown as archived/muted": the name of an archived row or column is now muted and italic.
  It was drawn like a live one before.
- An archived lane keeps "Remove from the grid" in its menu. People removed before this change
  still have their amounts; removing them again clears those. No data migration does it for
  them, because it would delete amounts without asking.
- BDD: new KAL-GFT-006 and KAL-GFT-007.
- Changed assertions: `test_archived_person_stays_only_in_years_with_cells` and its occasion
  twin were rewritten to the new rule, the person one as the acceptance criteria ask. The two
  old assertions each (2025 still shows the lane, 2026 does not) became three: 2025 shows it,
  2026 shows it because a gift there is bought, 2027, with only a planned amount, does not.
  "This year, nothing bought: gone" moved to `TestArchiveClearsAmounts`. Nothing was loosened.
- The gate's first attempt failed on the test database, not on the code: its tmpfs was full
  ("No space left on device") after two full `verify.sh --e2e` runs on one container. A fresh
  container fixed it; `chores.md` already lists the cause (`max_wal_size` in `test_db.sh`).

## Implementation

Landed on 2026-12-15 (PR #510).

| SHA | Author | Date | Message |
|---|---|---|---|
| `aa754053` | Dawid Adamski | 2026-12-15 | Merge pull request #510 from DawidAdamski/plan/gifts-remove-person-clears-amounts |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/gifts-remove-person-clears-amounts.jsonl
- docs/plans/README.md
- docs/plans/gifts-remove-person-clears-amounts.md
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/services/gift_service.py
- src/kaleta/views/gifts.py
- tests/e2e/test_gifts.py
- tests/integration/test_gift_grid.py
- tests/integration/test_irregular_fund.py
- tests/unit/services/test_gift_service.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
