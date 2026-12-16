---
plan_id: pointer-only-controls
title: Everything that answers a click also answers the keyboard
area: ux
effort: medium
status: archived
archived_at: 2026-12-16
roadmap_ref: ../../roadmap.md#ux
---

# Everything that answers a click also answers the keyboard

## Intent
On several pages a row, card or icon reacts to a click but cannot be reached with Tab: a
planned row in the ledger, the payment calendar's arrows and days, the report cards, the
saved reports. `needs-attention-banner-a11y` fixed one such place; this plan fixes the rest.
Finding F12 of the [audit](../../ux/modern-web-audit.md).

## Scope
1. **Use the browser's own button.** Where the table says "button", the element becomes
   `ui.element("button")` with `type="button"` and `PLAIN_BUTTON` (from
   [navigation-real-links](navigation-real-links.md)), plus the `flex …` classes that
   `ui.row` or `ui.column` gave it. Focus, role, Enter and Space then come for free.

   | Where | Becomes |
   |---|---|
   | `components/transaction_table.py` planned row | a `<q-btn icon="open_in_new">` in its actions cell, class `k-row-action`, emitting `open_planned`, with `@click.stop` and the label `t("transactions.open_planned")` (new: "Open the plan" / "Otwórz plan"). The row keeps its click. |
   | `payees.py` identity pattern | `<button type="button">` instead of `<span>`, same attributes and the same pop-up editor inside |
   | `payment_calendar.py` month arrows and the day panel's × | `icon_button` with the text of today's tooltip |
   | `payment_calendar.py` day cell | button, with no `aria-label`, so its day, marks and amounts are still read |
   | `reports/config_zone.py` filter's × | `icon_button` |
   | `reports/palette.py` field row | stays a row, as it is dragged and Firefox does not drag buttons: add `role="button"`, `tabindex="0"`, `keydown.enter` and `keydown.space.prevent` |
   | `reports/palette.py` saved report | the name becomes a button, the row loses its click, the × becomes `icon_button` |
   | `reports_canned/landing.py` card | `ui.link` around the card, no click handler. The link takes `flex-1 min-w-64 max-w-80`, the card `w-full h-full`. A class `.k-card-link` sets ink colour and no underline, with enough specificity to beat `a:not(.q-btn):not(.q-item)`. |
   | `import_view/queue_section.py` file row | the file name becomes a button bound to `click.stop`; the row keeps its click. Without `.stop` one click would select the file twice. |
   | `subscriptions/rows.py` note, only when `preview.can_toggle` | one button that stays in place and swaps its text between short and full, with `aria-expanded`. Two rows that hide each other would lose the focus. |
   | `wizard.py` setup section header | button with `aria-expanded` |

   A control is never put inside another control: where a row holds its own buttons, the
   name is the control and not the row.
2. **Focus ring.** In `theme.py`, `.k-plain-button`, `.k-card-link` and `[role="button"]` get
   `:focus-visible{outline:2px solid var(--k-ink);outline-offset:2px}`.

Not in scope: places that already work from the keyboard (`wizard_actions.py`,
`filter_bar.py`, `forecast.py`, `step_indicator.py`); the cells of `budget_plan/grid.py`,
which are deliberately not tab stops because each row's action menu opens the same dialogs;
arrow keys in the calendar; keyboard drag and drop in the report builder; a source-scanning
test for click handlers, which would need to follow variables and would miss the templates.

## Acceptance criteria

- `uv run pytest tests/e2e/test_pointer_only_controls.py tests/e2e/test_reports_builder.py tests/e2e/test_payee_identities.py tests/e2e/test_planned_transactions.py -q`
- `uv run python scripts/shots_unchanged.py 2d 3c 3d 3e`
- `uv run python scripts/shots_unchanged.py 2a --max-changed 0.5`
- `uv run python scripts/spec_coverage.py`

`shots_unchanged.py` compares the last commit with `main`, so commit before running it. The
planned row's new button is a visible addition to `2a`; 0.5 % leaves room for a few such
icons and not for a row that changed height.

Tests to write in `tests/e2e/test_pointer_only_controls.py`, all with the keyboard only:

- KAL-UIX-008: in the payment calendar, Enter on "Next month" shows the next month, and
  Space on a day opens its panel.
- KAL-UIX-009: in Reports, Enter on a report card opens that report.
- KAL-UIX-010: in the ledger, Enter on a planned row's "Open the plan" opens that plan.

## BDD
KAL-UIX-008, KAL-UIX-009 and KAL-UIX-010 as above, under "Interaction feedback".

## Touchpoints
Depends on: [icon-button-names](icon-button-names.md); stop if it is not merged. The nine
view files in the table, `src/kaleta/views/theme.py`, `src/kaleta/i18n/locales/en.json`,
`src/kaleta/i18n/locales/pl.json`, `tests/e2e/test_pointer_only_controls.py` (new),
`docs/bdd.md`.

## Open questions
None.

## Implementation notes
- **Two theme classes beside the focus ring.** `ICON_PLAIN` (`k-icon-plain`)
  takes an `icon_button` down to the box of the bare icon it replaces: no
  padding, no minimum size, icon at `--k-icon-px`. Without it the calendar
  arrows, the day panel's ×, the filter × and the saved report × would have
  grown to Quasar's button size and moved `3c` and `3e`. `CARD_LINK`
  (`k-card-link`) is the class the table asks for; its rule sits next to the
  other `a.…:not(.q-btn):not(.q-item)` exceptions, at higher specificity
  than the link rule it beats.
- **Calendar day padding moved into `.k-cal-day`.** A day is now a
  `.k-plain-button`, whose `padding:0` outranks Tailwind's `px-[9px] py-2`.
  First shot of `3c`: 0.637 % changed, every day's content flush with its
  border. After moving the padding into the theme rule: 0 %.
- **The planned row's button is in the Planned chip, not beside it.** As the
  table describes it (a `q-btn` next to the chip), the button widened the
  actions column, which is `auto-width` and so as wide as its widest cell,
  and every row of the ledger moved: `2a` changed 3.384 %, over the 0.5 %
  the plan allows. The button now takes the chip's icon slot (`q-chip__icon
  q-chip__icon--left`, at the dense chip's 1.25em), so the column keeps its
  width: 0.004 % changed, the `schedule` glyph replaced by `open_in_new`.
  Everything else the table asks for holds: a `q-btn`, `open_in_new`,
  emitting `open_planned`, `@click.stop`, named `t("transactions.open_planned")`.
  It does not take `k-row-action`: that class's rule sets its icon to 17 px,
  which would widen the chip again, and its muted colour is the chip's
  colour already. It has no tooltip of its own; the chip's tooltip covers
  it, and two would stack. The chip's label is now a `<span>`, so the
  existing check for the text "Planned" still finds an element of its own
  (KAL-PLN-011).
- **Layout kept by class.** The wizard header and the subscriptions note are
  `<button>`s with `nicegui-row`, the class `ui.row` gave them, so they lay
  out as before; the day cell takes `flex flex-col items-start`. `2d`, `3c`,
  `3d` and `3e` are 0 % changed.
- **Subscriptions note.** Only a note that can expand becomes a button; a
  short note stays a plain row, as there is nothing to do with it.
- **Focus ring (Scope 2)** is checked as `tests/e2e/test_navigation.py`
  checks the drawer's: `outline-style: solid` and `outline-width: 2px` on a
  focused day (`.k-plain-button`), report card (`.k-card-link`) and rail
  field (`[role="button"]`).
- **Tests.** `tests/e2e/test_pointer_only_controls.py` presses Tab from the
  top of the page until the control has the focus (at most 400 presses),
  then Enter or Space. Setup that is not under test (showing a payee's
  identities, opening the import's step 2) uses the pointer.
- **`.k-plain-button` outranks Tailwind on the same element.** Its
  `font:inherit` and `margin:0` beat `text-sm`, `font-medium` and `mt-0.5`
  (found by the critic, round 1). The queued file name and the payee pattern
  carry their type on an inner element; the subscription note carries its
  margin on a wrapper `div`. The calendar day's padding is in `.k-cal-day`
  for the same reason (above).
- **Focus after a redraw.** Picking a field in the report rail and loading a
  saved report call `palette_zone.refresh()`, which replaces the control the
  keyboard was on, so the focus fell back to the top of the page.
  `components/keep_focus.py` gives those controls a `js_handler` that emits
  the event, then focuses the redrawn control with the same data attribute
  (`data-rail-row`, `data-saved-report`). With the handler removed,
  KAL-UIX-011 fails on `to_be_focused`; with it, it passes. The first round
  of notes said a queued file did not need this because choosing it moved
  the wizard to the mapping step. That was wrong (the critic, round 2):
  `_set_active` redraws the queue and stays on step 2. Its name now takes
  the same handler, and KAL-UIX-013 checks the focus; with the handler
  removed it fails on `to_be_focused`.
- **Controls that remove themselves.** The day panel's × hides itself; the
  focus goes back to the day it was about (`emit_and_refocus(...,
  redrawn=False)`, the day is still there). A saved report's × deletes its
  row; the focus goes to the next saved report, else the previous one, else
  the first field of the rail. The handler waits for an element that was not
  on the page when the key was pressed, so it never focuses one that the
  redraw is about to replace. KAL-UIX-008 and 011 check both.
- **The filter's ×** is a button and works from the keyboard (KAL-UIX-011),
  but clearing the filter leaves the focus on the page: the chip that takes
  its place opens a menu on a click only and is not a tab stop. The chips and
  the sentence's slots are outside the plan's table; they are a line in
  `chores.md`.
- **Scenarios beyond the plan's three.** The BDD section names KAL-UIX-008
  to 010. Working Agreement §5 asks for a scenario for each new user-facing
  behaviour, and the critic asked for one for every control the table
  changes, so KAL-UIX-011 (report rail and saved reports), 012 (payee
  pattern), 013 (queued file), 014 (subscription note) and 015 (wizard setup
  header) were added, each with a test in the same file. All eight fail with
  `main`'s views and pass on the branch. The seed helpers gained
  `notes=` on `seed_subscription`, and `seed_saved_report` /
  `delete_saved_report`.
- **Fidelity report restored.** A local `restyle_fidelity.py shoot 3c`
  rewrote `docs/design/restyle/fidelity/3c.md` and a `commit -a` took it in;
  it is restored from `main`, as no critique ran on this branch.
- `i18n-verifier` was not run: the one new string is
  `transactions.open_planned`, added to `en.json` and `pl.json`, and read
  through `t()`.

## Implementation

Landed on 2026-12-16 (PR #530).

| SHA | Author | Date | Message |
|---|---|---|---|
| `c8af5844` | Dawid Adamski | 2026-12-16 | Merge pull request #530 from DawidAdamski/plan/pointer-only-controls |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/pointer-only-controls.jsonl
- docs/plans/chores.md
- docs/plans/pointer-only-controls.md
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/views/components/keep_focus.py
- src/kaleta/views/components/transaction_table.py
- src/kaleta/views/import_view/queue_section.py
- src/kaleta/views/payees.py
- src/kaleta/views/payment_calendar.py
- src/kaleta/views/reports/config_zone.py
- src/kaleta/views/reports/palette.py
- src/kaleta/views/reports_canned/landing.py
- src/kaleta/views/subscriptions/rows.py
- src/kaleta/views/theme.py
- src/kaleta/views/wizard.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_pointer_only_controls.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
