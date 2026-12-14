---
plan_id: navigation-real-links
title: Navigation entries are links, and all of them work from the keyboard
area: navigation
effort: medium
status: archived
archived_at: 2026-12-14
roadmap_ref: ../../roadmap.md#ux
---

# Navigation entries are links, and all of them work from the keyboard

## Intent
A sidebar entry cannot be opened in a new tab, is not announced as a link, and a collapsed
group cannot be opened without a mouse. Make the entries what they are: links in a
navigation landmark, with a real button for each group. Findings F9 and F10 of the
[audit](../../ux/modern-web-audit.md).

This costs no speed. `ui.navigate.to` already loads the whole page
(`window.open(url, "_self")` in NiceGUI 4.1.0), and Kaleta uses no `ui.sub_pages`.

## Scope
All in `src/kaleta/views/layout.py` and `theme.py` unless named.

1. **Sidebar entries.** Build each with one helper, `_nav_entry(icon, path, key)`, used for
   the pinned pair, the groups, API docs and Admin. It creates `ui.item()` without
   `on_click` and with the prop `href=<path>`; Quasar then renders an `<a>`. The active
   entry gets `aria-current="page"`. API docs also gets `target=_blank` and `rel=noopener`.
2. **Landmark.** A `ui.element("nav")` with `aria-label` = `t("nav.navigation")` holds the
   pinned pair, the groups, the hairline, API docs and Admin. `ui.space()` and the version
   stay outside it. Its classes are `w-full flex flex-col flex-none` with
   `gap:var(--nicegui-default-gap)`, so the spacing stays what the drawer gives today. The
   phone tab bar uses the same label now; give it a new key, `nav.tab_bar` ("Quick
   navigation" / "Szybka nawigacja").
3. **Plain button.** New class `.k-plain-button` (constant `PLAIN_BUTTON`): no border, no
   background, no padding, `margin:0`, `font:inherit`, `color:inherit`, `text-align:left`,
   `cursor:pointer`. [pointer-only-controls](../pointer-only-controls.md) reuses it.
4. **Group headers.** `ui.row()` becomes `ui.element("button")` with `type="button"`,
   `PLAIN_BUTTON` and `aria-expanded` `"true"` or `"false"`, updated by the existing toggle.
   Add `flex gap-4` to `NAV_GROUP_ROW`: the flex layout came from `ui.row`. `.k-nav-row`'s
   own padding must come after the reset.
5. **Tab bar.** The four tabs with a path become `ui.element("a")` with `href`; More stays a
   button. Replace the docstring's "Buttons rather than links" paragraph, whose reason does
   not hold.
6. **Palette rows.** Each row becomes `ui.element("a")` with `href`, the class `flex`, and no
   click handler, so Tab and Enter work without more code. Typing and pressing Enter keeps
   opening the first match, through the existing `_go`.
7. **Colours.** `a:not(.q-btn):not(.q-item)` in `theme.py` would turn tabs and palette rows
   accent-coloured. Leave that rule (a unit test pins it) and add, after it,
   `a.k-tabbar-item:not(.q-btn):not(.q-item){color:var(--k-muted)}`, the same for
   `.k-tabbar-item--active` with `--k-accent-text`, and
   `a.k-palette-row:not(.q-btn):not(.q-item){color:var(--k-ink)}`, all with
   `text-decoration:none`.
8. **Focus.** `.k-nav-item`, `.k-nav-row`, `.k-tabbar-item` and `.k-palette-row` get
   `:focus-visible{outline:2px solid var(--k-ink);outline-offset:-2px}`.

Not in scope: arrow keys in the palette, searching data from it, links inside page content,
the order or grouping of entries.

## Acceptance criteria

- `uv run pytest tests/e2e/test_navigation.py tests/e2e/test_dashboard_desktop.py tests/e2e/test_dashboard_mobile.py tests/e2e/test_import_leave_guard.py -q`
- `uv run python scripts/shots_unchanged.py 1c 1f 2a`
- `uv run python scripts/spec_coverage.py`

This is the plan of the series with real visual risk: the result must look as it does
today. `shots_unchanged.py` compares the last commit with `main`, so commit before running it.

Tests to write in `tests/e2e/test_navigation.py`:

- KAL-NAV-010: each sidebar entry is a link whose `href` is its route, and the current
  page's entry alone has `aria-current="page"`.
- KAL-NAV-011: the collapse state is shared by the whole suite, so first press Enter on the
  Setup header if its `aria-expanded` is `true`. Then Enter opens it and Accounts is
  visible; Space closes it.
- KAL-NAV-012: open the palette, Tab from the field to a row, press Enter; that page opens.

## BDD
KAL-NAV-010, KAL-NAV-011 and KAL-NAV-012 as above, under "Navigation".

## Touchpoints
Depends on: [page-shell-semantics](page-shell-semantics.md); stop if it is not merged.
`src/kaleta/views/layout.py`, `src/kaleta/views/theme.py`,
`src/kaleta/i18n/locales/en.json`, `src/kaleta/i18n/locales/pl.json`,
`tests/e2e/test_navigation.py`, `tests/e2e/test_dashboard_desktop.py` (one test's own data),
`docs/bdd.md`, `docs/plans/chores.md`.

## Open questions
None.

## Implementation notes

- **The entries carry `aria-label`**, which the scope does not mention. The 64px rail hides
  the label with `display:none`, and a link without text has no name.
- **`href` is written as the plain path.** `ui.navigate.to` also puts NiceGUI's URL prefix in
  front, but Kaleta is never served under one.
- **Nothing changed in the pictures.** Besides the three artboards of the criterion (0 %), the
  drawer, the drawer with Setup toggled, the palette and the phone's drawer were compared with
  `main` once by hand, in light and in dark: 0 % each.
- **`_click_nav` in `test_navigation.py` lost its retry.** It covered a click whose trip to the
  server got lost; a link makes no such trip.
- **`test_recent_transactions_dates_rows_month_day` was failing on `main`** when its file ran
  without the files before it, as in this plan's criterion: it read a transaction it did not
  create. It now seeds one and removes it. Its assertions are unchanged.
- **The tab bar** is checked in `test_navigation.py` under KAL-NAV-006: four links, and More
  as a button.

## Implementation

Landed on 2026-12-14 (PR #502).

| SHA | Author | Date | Message |
|---|---|---|---|
| `a04f5fb3` | Dawid Adamski | 2026-12-14 | Merge pull request #502 from DawidAdamski/plan/navigation-real-links |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/navigation-real-links.jsonl
- docs/plans/chores.md
- docs/plans/navigation-real-links.md
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/views/layout.py
- src/kaleta/views/theme.py
- tests/e2e/test_dashboard_desktop.py
- tests/e2e/test_navigation.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
