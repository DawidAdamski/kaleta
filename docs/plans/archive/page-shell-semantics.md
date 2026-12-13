---
plan_id: page-shell-semantics
title: Each page states its language, its name and its colour scheme
area: ux
effort: small
status: archived
archived_at: 2026-12-13
roadmap_ref: ../../roadmap.md#ux
---

# Each page states its language, its name and its colour scheme

## Intent
A screen reader is not told whether Kaleta is in Polish or English, and no page has a
heading that says where you are. A dark-mode user sees a light page first on every
navigation. All three are fixed in the shared page shell. Findings F6–F8 of the
[audit](../../ux/modern-web-audit.md).

## Scope
1. **One place for the head.** New `src/kaleta/views/page_head.py`:
   - `page_head_html(stored_language: str, *, dark: bool) -> list[str]`, a pure function
     the unit tests call;
   - `install_page_head(*, dark: bool)`, which reads `app.storage.user["language"]`
     (default `en`) and passes each part to `ui.add_head_html`.

   `page_layout` and `auth_page_shell` call the second one in place of their own two
   `add_head_html` lines (PWA head, theme CSS). The parts, in order:
   - `<script>document.documentElement.lang = "<lang>";</script>`. `<lang>` is the stored
     value if it is in `available_languages()`, otherwise `en`. A script, because NiceGUI
     fixes `lang` per page function and Kaleta's language is per user.
   - the PWA head;
   - the theme CSS;
   - when `dark`: a script that sets the content of `#nicegui-color-scheme` to `dark`, and
     `body:not(.body--light):not(.body--dark){background-color:#171613}`. Quasar puts one
     of the two classes on `<body>` when it mounts, so the rule applies only before that
     and cannot fight the toggle.
2. **`theme-color` follows the mode.** `PWA_HEAD` becomes `pwa_head(*, dark: bool)` and
   sends `#F3EFE7` or `#171613`. No live update when the mode is toggled: every
   navigation is a full page load and sends the right value.
3. **One level-1 heading per page.** The page name in the header
   (`ui.label(title).classes(HEADER_PAGE)`) gets `role="heading" aria-level="1"`. On phones
   `.k-header-page` is `display:none`, which hides it from screen readers too; hide it
   visually instead (`position:absolute`, a 1px box, `clip-path:inset(50%)`,
   `overflow:hidden`, `white-space:nowrap`). On the auth pages the `AUTH_TITLE` label gets
   the same two attributes.

   Why the header and not the title in the page: about ten pages (Settings, Tags, Rules,
   Net worth and others) have no such title, and the payment calendar's is the month. For
   jumping past the sidebar there is already a `<main>` landmark around the content.
4. Auth pages keep their light look: `install_page_head(dark=False)`.

Not in scope: headings below level 1, Quasar's own language pack, a dark mode that follows
the system, any visual change after the page has mounted. As nothing looks different, no
fidelity report is refreshed; their hashes go stale because `theme.py` and `layout.py`
change.

## Acceptance criteria

- `uv run pytest tests/unit/views/test_page_head.py tests/unit/test_pwa.py -q`
- `uv run pytest tests/e2e/test_page_shell.py -q`
- `uv run python scripts/spec_coverage.py`

Tests to write. Language and dark mode are stored per login on the server, so the e2e tests
that change them use a context of their own and sign in there with `login()`, never the
shared `page` fixture.

- Unit: the head for `pl`, for `en`, and for an unknown value (`en`); the dark parts are
  present only when `dark`.
- E2e KAL-UIX-003: with Polish set, `<html lang>` is `pl`; with English, `en`.
- E2e KAL-UIX-004: at 1360 and at 390 pixels, Transactions has exactly one level-1 heading,
  named "Transactions".
- E2e KAL-UIX-005: turn dark mode on in a context made with `service_workers="block"`, then
  block `nicegui.js` with `page.route` and reload; the computed body background is
  `rgb(23, 22, 19)`.

## BDD
KAL-UIX-003, KAL-UIX-004 and KAL-UIX-005 as above, under "Interaction feedback".

## Touchpoints
Depends on: [pwa-cache-privacy](pwa-cache-privacy.md); stop if it is not merged.
`src/kaleta/views/page_head.py` (new), `src/kaleta/views/layout.py`,
`src/kaleta/views/auth_common.py`, `src/kaleta/views/theme.py`, `src/kaleta/pwa.py`,
`tests/unit/test_pwa.py` (`PWA_HEAD` becomes a function),
`tests/unit/views/test_page_head.py` (new), `tests/e2e/test_page_shell.py` (new),
`docs/bdd.md`, and the mentions of `PWA_HEAD` in `docs/architecture.md`,
`docs/tech-stack.md` and ADR-17.

## Open questions
None.

## Implementation notes

- **The list of languages is read once.** `available_languages()` parses every locale file
  on each call, and the head is built on every navigation. `page_head.py` keeps the codes
  after the first call; they cannot change while the app runs.
- **Only a shipped code reaches the script**, so a stored value cannot inject into it; a
  unit test tries one with a quote.
- **`is_dark` is read earlier in `page_layout`**, because the head needs it. Nothing else
  about it changes.
- **`KNOWN` in `tests/e2e/test_accessibility.py` loses its `html-has-lang` entries**, 14 in
  all. That file is not among the touchpoints, but its test fails while a fixed problem is
  still listed. axe now reports no missing language on any page it checks.
- **KAL-UIX-004 also covers the login page**, since scope 3 gives it a heading too.
- **Checked by hand, not in a test:** the body's colour sampled on every frame while three
  pages loaded in dark mode was `rgb(23, 22, 19)` throughout.

## Implementation

Landed on 2026-12-13 (PR #491).

| SHA | Author | Date | Message |
|---|---|---|---|
| `29dd0506` | Dawid Adamski | 2026-12-13 | Merge pull request #491 from DawidAdamski/plan/page-shell-semantics |

**Files changed:**
- docs/adr/017-progressive-web-app-pwa-support.md
- docs/architecture.md
- docs/bdd.md
- docs/harness/runs/page-shell-semantics.jsonl
- docs/plans/page-shell-semantics.md
- docs/tech-stack.md
- src/kaleta/pwa.py
- src/kaleta/views/auth_common.py
- src/kaleta/views/layout.py
- src/kaleta/views/page_head.py
- src/kaleta/views/theme.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_page_shell.py
- tests/unit/test_pwa.py
- tests/unit/views/test_page_head.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
