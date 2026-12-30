---
plan_id: spa-screens-import
title: Port the import screen
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the import screen

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

Import is one page and about 3,000 lines of view code. It gets its own plan because the risk is in its rules, not its layout.

This is a parent plan: one `spa-screen-<name>` plan and one pull request per
screen, following `docs/architecture/porting-a-screen.md`. The inventory may
merge or drop entries.

## Screens

- Import (`import_view/`)

## Points to watch

- `import_page` (`import_view/page.py`) has a cyclomatic complexity of 147. Write characterisation tests for the whole flow before touching it.
- The queue survives navigation today. Decide where it lives: on the server for the session, or in the browser.
- `parse_csv` in `src/kaleta/services/import_service.py` is in `docs/plans/chores.md`. Split it before the port.
- `POST /api/v1/imports` already exists. The screen and the API must end on one pipeline.
- Fixtures are made up. Never build one from a real bank export.
- Uploads are untrusted input: keep the size and type checks on the server.

## Scope

- In: the screens above, the rules they hide moved into services, the old views
  deleted, their end-to-end tests ported.
- Not in scope: new features, a new look, screens of other groups.

## Acceptance criteria

- `test ! -e src/kaleta/views/import_view`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD

No new ids. The existing scenarios of these screens keep their ids and their
meaning; a scenario that is still `@manual` is automated before its screen is
ported.

## Touchpoints

- `web/src/`, `src/kaleta/views/`, `src/kaleta/services/`, `tests/e2e/`,
  `docs/bdd.md`

## Open questions

- Order inside the group. Default: smallest first, so the shared components
  exist before the largest screen needs them.

## Implementation notes

- 2026-12-30: two waves. [spa-import-wave-a](archive/spa-import-wave-a.md) adds the tests
  and moves the rules into services with no screen change; wave B ports the page.
- 2026-12-30, the owner: the queue of files stays in the browser. The server parses
  an upload and keeps nothing, as KAL-CSV-042 says, because a server-side queue
  would hold plain-text statements.
