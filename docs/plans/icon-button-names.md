---
plan_id: icon-button-names
title: Every icon-only button has a name
area: ux
effort: medium
status: in-progress
roadmap_ref: ../roadmap.md#ux
---

# Every icon-only button has a name

## Intent
64 of the 74 icon-only buttons built in Python, and most of those written in table
templates, are announced as just "button". A row with Edit and Delete is two identical
buttons, one of them destructive. Name them all and add a test that stops the next unnamed
one. Finding F11 of the [audit](../ux/modern-web-audit.md).

## Scope
1. **Component.** New `src/kaleta/views/components/icon_button.py`:

   ```python
   def icon_button(
       icon: str,
       label: str,
       on_click: Handler[ClickEventArguments] | None = None,
       *,
       color: str | None = "primary",
       tooltip: bool = True,
   ) -> ui.button
   ```

   It returns `ui.button(icon=icon, on_click=on_click, color=color)` with
   `props["aria-label"] = label` and, when `tooltip`, `.tooltip(label)`. The label is set as
   a value, not as props text, so a translation with a quote in it cannot break out. Callers
   keep chaining `.props(...)` and `.classes(...)`.
2. **The 64 unnamed buttons** use it. A button that has a tooltip uses that text as its
   label. A button without one gets a label from this table and `tooltip=False`, so nothing
   changes on screen:

   | Icon | Label |
   |---|---|
   | `edit` / `delete` / `save` | `common.edit` / `common.delete` / `common.save` |
   | `close` | `common.close` |
   | `close` in `transactions/split_editor.py` and `wizard_scenarios.py`, which remove a line | new `common.remove` ("Remove" / "Usuń") |
   | `more_vert` | `common.actions` |
   | `menu` | `nav.navigation` |
   | `chevron_left` / `chevron_right` | new `common.previous` / `common.next` ("Previous" / "Poprzednie", "Next" / "Następne") |

   Buttons whose icon changes after they are built (sidebar mini, dark mode, notification
   bell) keep one label that names the action. The ten buttons that already have an
   `aria-label` stay as they are.
3. **Table templates.** Each icon-only `<q-btn>` without a label gets
   `aria-label="…"`, with the text passed through `html.escape(label, quote=True)`:

   | File | Buttons |
   |---|---|
   | `rules.py` | edit, delete |
   | `payees.py` | edit, delete; identity × = `common.remove` |
   | `planned_transactions.py` | edit, delete; `publish` = `planned.post`; `power_settings_new` = new `planned.toggle_active` ("Switch on or off" / "Włącz lub wyłącz") |
   | `settings/import_tab.py` | edit, delete; `toggle_on` = new `settings.import_rule_toggle` ("Switch on or off" / "Włącz lub wyłącz") |
   | `settings/data_tab.py` | delete |
   | `settings/security_tab.py` | `block` = new `settings.security_token_revoke` ("Revoke token" / "Unieważnij token") |

4. **Test.** `tests/unit/views/test_icon_button_names.py` parses every file in
   `src/kaleta/views/` and fails on:
   - a `ui.button(...)` with `icon=`, no positional argument, no `text=` and no
     `aria-label`, either in its call chain or set later as `<name>.props["aria-label"]`;
   - an icon-only `<q-btn>`. Join the constant parts of each string or f-string, take every
     `<q-btn …>` opening tag on its own (a `>` inside quotes does not end it), and fail when
     it has `icon=` but none of `label=`, `:label=`, `aria-label=`, `:aria-label=`. One check
     per string is not enough: in `payees.py` one labelled button would excuse four others.

Not in scope: buttons with visible text, clickable elements that are not buttons
([pointer-only-controls](pointer-only-controls.md)), naming the row in the label ("Delete
Groceries"), any visual change. No fidelity report is refreshed; their hashes go stale
because `layout.py` changes.

## Acceptance criteria

- `uv run pytest tests/unit/views/test_icon_button_names.py -q`
- `uv run pytest tests/e2e/test_icon_button_names.py tests/e2e/test_accessibility.py -q`
- `uv run python scripts/spec_coverage.py`

E2e KAL-UIX-007: seed an account with a unique name, find its row by that name, and in that
row find one button "Edit" and one button "Delete", both with `exact=True`.

## BDD
KAL-UIX-007 "An icon button says what it does", under "Interaction feedback".

## Touchpoints
Depends on: [navigation-real-links](archive/navigation-real-links.md) and
[axe-accessibility-gate](archive/axe-accessibility-gate.md); stop if either is not merged. In
`src/kaleta/views/`: `components/icon_button.py` (new), `accounts.py`, `budget_builder.py`,
`budgets/dialogs.py`, `categories.py`, `components/filter_bar.py`,
`components/notification_bell.py`, `components/transaction_table.py`, `error_handling.py`,
`import_view/page.py`, `import_view/queue_section.py`, `institutions.py`, `investments.py`,
`irregular_fund.py`, `layout.py`, `net_worth.py`, `payment_calendar.py`,
`personal_loans/rows.py`, `reports/config_zone.py`, `safety_funds.py`,
`subscriptions/rows.py`, `tags.py`, `transactions/split_editor.py`, `wizard_scenarios.py`,
and the six template files above. Also both locale files in `src/kaleta/i18n/locales/`,
`tests/unit/views/test_icon_button_names.py` (new), `tests/e2e/test_icon_button_names.py`
(new), the `KNOWN` list in `tests/e2e/test_accessibility.py`, `docs/bdd.md`.

Existing e2e tests that find a button by its icon text or position may need a new locator;
list each one in the notes.

## Open questions
None.

## Implementation notes

- 64 buttons converted, as counted in the plan; the ten that had an `aria-label` are untouched.
  With the old view files the unit test fails on the 29 files listed in the touchpoints.
- **Chart types in the report builder.** A chart type that cannot draw the query has the reason
  as its tooltip, so the reason is now its name too. That is the plan's rule (the tooltip is the
  label), and the button is disabled at that moment.
- The icon picker on `/tags` names each button after its icon ("bookmark_border"), which is the
  tooltip it already had and the value it puts in the field. These names are not translated.
- A name given on a later line counts only inside the same function, so that a variable reused
  elsewhere in the file does not excuse an unnamed button.
- `KNOWN` in `tests/e2e/test_accessibility.py` loses its 13 `button-name` entries: axe finds no
  unnamed button on any of the pages it checks.
- E2e locators: none broke. `test_transactions_keep_place.py` found the "next page" button by its
  icon text because it had no name; it now uses the name.
- The e2e test also reads a planned payment's row, because those buttons come from a table
  template and not from the component.
