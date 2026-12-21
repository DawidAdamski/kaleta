---
plan_id: spa-foundation
title: SPA foundation — project, shell, client and build
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# SPA foundation — project, shell, client and build

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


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

(filled in as work progresses)
