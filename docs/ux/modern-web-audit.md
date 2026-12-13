# Modern web audit (2026-12-13)

How Kaleta's browser side compares with current web-platform practice. The
yardstick is Google's *Modern Web Guidance* catalogue; the guides used were
`accessibility`, `navbar`, `forms`, `autofill-sign-in-form`, `sms-otp-form`,
`dark-mode`, `performance` and `security`. The work that follows is in eight
plans, listed in the [plans index](../plans/README.md).

## How it was checked

- Reading `src/kaleta/views/`, `src/kaleta/static/`, `pwa.py`,
  `security_headers.py` and the installed NiceGUI 4.1.0.
- A syntax-tree count over every view (icon-only buttons, clickable elements).
- HTTP responses of a local instance with example data: the login page, the
  static files and their headers.
- Contrast ratios computed from the colour tokens in `theme.py`.

**Not checked:** nothing was measured in a real browser. There are no axe
results, no Core Web Vitals and no screen-reader pass behind this document.
Plan 1 adds the axe check and goes first for that reason. The guidance tool's own `legacy-scan` found nothing,
but it read only 2 files: Kaleta's CSS and JavaScript live in Python strings,
which it does not open. That result says nothing either way.

## What already meets the guidance

- Security headers: CSP, COOP, COEP, CORP, `Permissions-Policy`, HSTS behind TLS.
- Pages are served `no-store`; NiceGUI's assets are versioned and `immutable`.
- Fonts are self-hosted, `woff2`, `font-display: swap`.
- `prefers-reduced-motion` and safe-area insets are respected.
- Body, muted, income, expense and warning text pass 4.5:1 in both modes.
- The phone tab bar uses `<nav>`, real buttons and `aria-current`.

## Findings

| # | Finding | Evidence | Why it matters | Plan |
|---|---|---|---|---|
| F1 | The service worker stores the page `/` when it installs or updates. The normal first install happens on the login page, signed out (see F2); but if the browser is signed in at that moment, the stored copy holds the account's e-mail (header menu), and logging out does not remove it. `no-store` does not stop this: the Cache API ignores it. Dashboard figures are **not** in that copy, because they arrive later over the websocket. | `static/sw.js:4`, `views/layout.py` (account menu), `views/dashboard.py` (`_viewport_is_mobile` waits for the socket) | Data left on a shared device. Low to moderate: one e-mail address, under a condition | 2 |
| F2 | The offline page does not work after a normal first visit: signed out, `/` answers 307 to `/login`, and browsers refuse to use a redirected response for a navigation. | `static/sw.js:36-41`; `GET /` → 307 | Offline shows a browser error | 2 |
| F3 | The worker stores error responses too, and its cache name never changes between releases, so a changed `/static/` file never reaches an existing browser. | `static/sw.js:1,44-54` | Stale or broken assets that a reload does not fix | 2 |
| F4 | Static files are sent `Cache-Control: public` together with `Set-Cookie: kaleta_session`. | `GET /static/icons/icon.svg`, `GET /_nicegui/4.1.0/static/nicegui.js` | A badly configured shared proxy could hand one person's session cookie to another | 2 |
| F5 | iOS gets an SVG as its home-screen icon, which it does not support. | `pwa.py:21` | Blank or screenshot icon | 2 |
| F6 | `<html>` has no `lang`, in either language. | `GET /login` → `<html dir="ltr">` | WCAG 3.1.1 (A): Polish text read with the wrong voice | 3 |
| F7 | No page has a heading. | no heading element or role in `views/` | A screen-reader user is not told which page this is. (Content does sit in a `<main>` landmark.) | 3 |
| F8 | A dark-mode user gets a light page first: the server always sends `color-scheme: light` and the light ground colour, and the dark class arrives with JavaScript. `theme-color` is always light. | `GET /login`, `pwa.py:16`, `views/layout.py` | Light flash on every navigation | 3 |
| F9 | Sidebar entries are not links. The code comment says a link would cost a full page load, but `ui.navigate.to` is already one (`window.open(url, "_self")`). | `views/layout.py`, NiceGUI `static/nicegui.js:561` | No open-in-new-tab; not announced as navigation | 6 |
| F10 | Sidebar group headers and ⌘K palette rows cannot be reached by keyboard. | `views/layout.py:227,487` | WCAG 2.1.1 (A) | 6 |
| F11 | 64 of 74 icon-only buttons have no accessible name. 38 of them have a tooltip, which Quasar does not expose as a name. Six files have more of them in table templates, "Revoke token" and "Delete rate" among them. | syntax-tree count; `<q-btn` search | WCAG 4.1.2 (A): announced as just "button" | 7 |
| F12 | 14 more click targets outside the sidebar and the palette are plain elements without a role or a tab stop, and two more sit in table templates: the planned row in the ledger and the payee identity. | syntax-tree count; `components/transaction_table.py:291`, `payees.py:528` | WCAG 2.1.1 (A) | 8 |
| F13 | The login, sign-up, reset, join, change-password and code forms have no `<form>` and no `autocomplete`; e-mail fields are plain text. | `views/auth_common.py`, `views/login.py` | Password managers and phone keyboards cannot help; WCAG 1.3.5 (AA) | 4 |
| F14 | A failed login is not announced. | `auth_error_slot` in `views/auth_common.py` | WCAG 4.1.3 (AA) | 4 |
| F15 | In 12 add and edit dialogs Enter does not save, although the code means it to: `ui.keyboard` ignores keys while a field has the focus. | `ui.keyboard` in `categories.py`, `accounts.py`, `institutions.py`, `tags.py`, `payees.py`, `planned_transactions.py`, `budget_plan/dialogs.py` | Keyboard entry is a success criterion in the PRD | 5 |

Two one-line findings went to the [chore inbox](../plans/chores.md): the
`text-slate-400` contrast and an unused 352 kB font file.

## Considered and left out

| Idea | Why not |
|---|---|
| CSP nonces, Trusted Types | NiceGUI and Vue need inline scripts and `eval`; already recorded in `security_headers.py`. |
| View transitions between pages | The page is empty until Vue mounts, so there is nothing to animate to. |
| Prerendering with speculation rules | Each prerender builds a server-side NiceGUI client and runs its queries. |
| UnoCSS instead of the in-browser Tailwind build (287 kB) | May help load time, but nobody has measured the load yet. Measure first. |
| Passkeys | A product decision, not a defect. |
| Dark mode following the system setting | Changes a default users see; needs the owner's decision. |
| Native `<dialog>` / popover instead of Quasar's | Replaces a working framework component for no user-visible gain. |
