---
plan_id: spa-foundation
title: SPA foundation — project, shell, client and build
area: frontend
effort: large
status: archived
archived_at: 2026-12-21
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# SPA foundation — project, shell, client and build

Parent: [leave-nicegui](../leave-nicegui.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).


## Intent

Everything a ported screen needs, before the first one: a frontend project, a
shell that matches today's layout, a typed API client, translations and a build.

## Scope

- `web/`: Vue 3, Quasar, TypeScript in strict mode, Vite, Vue Router, Pinia,
  with a committed lockfile and pinned versions.
- **Serving.** One list of ported paths, empty at first. The server answers
  those with the SPA shell, behind the same page guard as NiceGUI pages
  (`src/kaleta/auth/middleware.py`). Assets come from `/spa/` with hashed names.
- **Shell.** Header, navigation, notification bell, bug report dialog, language
  and dark mode, matching `src/kaleta/views/layout.py`. A link to a screen that
  is not ported is a normal page load.
- **API client** generated from the OpenAPI document the app already builds
  (`src/kaleta/api/docs.py`). One place turns `{"error": {"code", "message"}}`
  into a toast, a 401 into the login page and a 423 into the unlock page.
- **Translations.** `en.json` and `pl.json` stay the only source; the build
  reads them. No second set of keys.
- **Design tokens** exported from `src/kaleta/views/theme.py`, not copied.
- **Money** arrives as a string and is never parsed into a float for arithmetic.
  Totals come from the API.
- **CSP.** SPA paths get a policy without `unsafe-inline` and `unsafe-eval` for
  scripts and without websockets. NiceGUI pages keep theirs.
- **Lint limits from the first day**: `complexity` 10, `max-depth` 3 and
  `max-lines-per-function` 60, for `.ts` and `.vue` files.
- **Container.** A Node build stage in `Containerfile` and `Containerfile.full`;
  the runtime image gets the built files only.
- Component tests with Vitest. End-to-end tests stay in pytest-playwright, so
  `scripts/spec_coverage.py` keeps working.

Not in scope: porting a screen, offline data, server-side rendering, and the
`verify.sh` change, which is `spa-gate-checks`.

## Acceptance criteria

- `test -f web/package.json`
- `uv run pytest tests/integration -q -k "spa_shell"`
- `uv run pytest tests/e2e -q -k "spa_shell"`
- `grep -q "KAL-SPA-007" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` The container image builds and serves the shell.

## BDD (reserved ids)

- KAL-SPA-005: a signed-out visitor to a ported path reaches the login page and
  returns to that path.
- KAL-SPA-006: the shell shows the member's language and theme.
- KAL-SPA-007: an SPA page's policy allows no inline scripts and no `eval`.

The tests use a shell-only path that exists in the test app, not in production.

## Touchpoints

- `web/`, `src/kaleta/main.py`, `src/kaleta/security_headers.py`,
  `src/kaleta/pwa.py`, `Containerfile`, `Containerfile.full`,
  `.github/workflows/ci.yml`, `docs/tech-stack.md`

## Open questions

- Package manager. Default: npm, because it needs nothing beyond Node.
- Charts. Default: the library behind NiceGUI's `ui.echart`, so options carry
  over. Loaded only on screens with charts.

Look up the current Vue, Quasar and Vite documentation before writing the
configuration; this plan names no versions on purpose.

## Implementation notes

**Porting a screen**, in this order:

1. Move its rules into a service and fill its API.
2. `web/src/screens/<name>.vue`, and its path, title and loader in
   `web/src/screens.ts`.
3. The path in `PORTED_PATHS` in `src/kaleta/spa.py`, written the same way.
4. Delete the view and its `register()` in `src/kaleta/main.py`.
5. `npm run generate`. A Vitest test fails when 2 and 3 disagree, and
   `tests/unit/test_export_web.py` when this step was forgotten.
6. New selectors in the screen's end-to-end tests.

**Decisions**

- The list of ported paths is a Python constant, exported to the frontend. No
  setting can change it.
- A ported path without a build answers 503 and says how to build; the start logs
  an error. Refusing to start would stop everybody who works on Python only.
- The build goes to `src/kaleta/web_dist/`: inside the package, so that the app
  and a wheel find it, and not called `dist` or `build`, which `.gitignore` drops
  everywhere. The wheel names it in `artifacts`, because hatch skips ignored files.
- `style-src` is strict too. Quasar and Vue set styles through the CSSOM, which a
  policy does not restrict; the end-to-end test opens every overlay and finds
  nothing refused. ECharts is not installed yet. Its HTML tooltip writes inline
  styles: try `renderMode: 'richText'` before loosening the policy.
- The server writes `lang` and the dark class into the page, as `page_head.py`
  does for NiceGUI, but without a script.
- Quasar's stylesheet sits in a cascade layer, as in NiceGUI. `theme.py` is
  written against that order.
- Tailwind is not used. The few layout rules behind the utility classes of
  `layout.py` are in `web/src/shell/shell.css`.
- One language is loaded, without English to fall back on, so a unit test now
  holds the locale files to the same keys. A key that does not exist is a compile
  error.
- `parseFloat` is a lint error: amounts are strings, and totals come from the API.
- "Mark all as read" sends one request per unread item, because the API has no
  route for all of them.
- TypeScript 5.9, not 7: `typescript-eslint` and `openapi-typescript` do not
  support 7 yet.
- `npm run dev` rebuilds for the Python app instead of running Vite's server, so
  development has the real policy and the real cookie.

**Dependencies.** Bundled: `vue`; `quasar` and `@quasar/extras` (components, icon
font); `vue-router`; `pinia`, with `@vue/devtools-api`, which version 4 requires;
`openapi-fetch` (the typed client). Development only: `vite`,
`@vitejs/plugin-vue`, `@quasar/vite-plugin` (loads only the components in use),
`typescript`, `vue-tsc`, `@types/node`, `openapi-typescript`, `vitest`,
`@vue/test-utils`, `happy-dom`, `eslint`, `@eslint/js`, `typescript-eslint`,
`eslint-plugin-vue`, `eslint-config-prettier`, `prettier`. Licences are MIT,
Apache-2.0, ISC, BSD, BlueOak, Python-2.0 and MPL-2.0 (a build tool), all
compatible with AGPL-3.0; the build writes `licenses.md` for what it bundles. No
package may run an install script (`web/.npmrc`). Two `overrides` replace
versions of `glob` and `minimatch` with known advisories, in test tools only.

**What the shell lacks until the API has it**

- Sign out: no route. **It has to exist before the first screen is ported.**
- Saving the dark mode, the collapsed sidebar and the closed navigation groups:
  no route, so they last until the page is left.
- Filing a problem report: no route. The dialog offers the prefilled GitHub issue.
- The Administration and API Docs entries and the demo banner: `/session` does not
  carry these flags.
- Localised refusals: the API sends the English message only.
- Posting due planned transactions at the start of a session.

**Found on the way.** The API refuses a session whose family is not active; the
page guard does not look at the family, and the login page sends a signed-in
browser back. The SPA would go round in circles, so a second 401 in a row at the
start shows an error instead. The guard should learn the same rule.

## Implementation

Landed on 2026-12-21 (PR #554).

| SHA | Author | Date | Message |
|---|---|---|---|
| `7c256126` | Dawid Adamski | 2026-12-21 | Merge pull request #554 from DawidAdamski/plan/spa-foundation |

**Files changed:**
- .dockerignore
- .github/dependabot.yml
- .github/workflows/ci.yml
- .gitignore
- Containerfile
- Containerfile.full
- docs/architecture.md
- docs/bdd.md
- docs/plans/README.md
- docs/plans/spa-foundation.md
- docs/tech-stack.md
- pyproject.toml
- scripts/export_web.py
- src/kaleta/auth/middleware.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/security_headers.py
- src/kaleta/spa.py
- tests/e2e/spa_shell_app.py
- tests/e2e/test_spa_shell.py
- tests/integration/test_spa_shell.py
- tests/unit/test_export_web.py
- tests/unit/test_spa.py
- web/.npmrc
- web/.prettierignore
- web/.prettierrc.json
- web/eslint.config.js
- web/index.html
- web/package-lock.json
- web/package.json
- web/src/BootError.vue
- web/src/api/client.ts
- web/src/api/session.ts
- web/src/app.ts
- web/src/browser.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/generated/theme.css
- web/src/i18n.ts
- web/src/main.ts
- web/src/report.ts
- web/src/router.ts
- web/src/screens.ts
- web/src/shell/AccountMenu.vue
- web/src/shell/AppLink.vue
- web/src/shell/AppShell.vue
- web/src/shell/BugReportDialog.vue
- web/src/shell/CommandPalette.vue
- web/src/shell/EmptyScreen.vue
- web/src/shell/IconButton.vue
- web/src/shell/NavDrawer.vue
- web/src/shell/NavEntry.vue
- web/src/shell/NotificationBell.vue
- web/src/shell/NotificationCard.vue
- web/src/shell/ShellHeader.vue
- web/src/shell/ShortcutsDialog.vue
- web/src/shell/TabBar.vue
- web/src/shell/githubIssue.ts
- web/src/shell/initials.ts
- web/src/shell/navigation.ts
- web/src/shell/shell.css
- web/src/shell/shortcuts.ts
- web/src/stores/session.ts
- web/src/stores/shell.ts
- web/src/style.css
- web/tests/app.test.ts
- web/tests/screens.test.ts
- web/tests/session.test.ts
- web/tests/setup.ts
- web/tests/support.ts
- web/tests/texts.test.ts
- web/tsconfig.json
- web/vite.config.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
