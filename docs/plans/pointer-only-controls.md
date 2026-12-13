---
plan_id: pointer-only-controls
title: Everything that answers a click also answers the keyboard
area: ux
effort: medium
status: draft
roadmap_ref: ../roadmap.md#ux
---

# Everything that answers a click also answers the keyboard

## Intent
On several pages a row, card or icon reacts to a click but cannot be reached with Tab: a
planned row in the ledger, the payment calendar's arrows and days, the report cards, the
saved reports. `needs-attention-banner-a11y` fixed one such place; this plan fixes the rest.
Finding F12 of the [audit](../ux/modern-web-audit.md).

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
`2a` is not repeatable until a transaction's tags have a fixed order (see
[chores](chores.md)): fix that on its own branch first, or `2a` fails at random.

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
