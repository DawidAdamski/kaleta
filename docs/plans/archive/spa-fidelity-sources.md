---
plan_id: spa-fidelity-sources
title: The fidelity check photographs ported screens
area: harness
effort: small
status: archived
archived_at: 2026-12-22
harness: true
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# The fidelity check photographs ported screens

Parent: [leave-nicegui](../leave-nicegui.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).

## Intent

`scripts/restyle_fidelity.py` knows only the NiceGUI views. Each artboard
names its sources under `src/kaleta/views`, hashes `*.py` files only, and
its prepare hooks click NiceGUI classes (`.k-chip-types`, `.k-ledger-card`).
When a screen with an artboard moves to the SPA, its view folder is deleted
and `shoot`, `critique` and `check` stop with "source not found". The first
such screen is `/transactions` (artboard `2a`, plan
`spa-screen-transactions`); `3b` and `3d` follow in the insight and
planning waves.

This plan teaches the script about ported screens, so that Working
Agreement §12 keeps applying after a port. The script is a protected
harness file, so this is its own plan, run by the maintainer.

## Scope

- `Artboard` gets an optional `spa_sources: tuple[str, ...]` and an
  optional `spa_prepare: str | None`.
- An artboard counts as ported when its route is matched by
  `kaleta.spa.PORTED_PATHS` (the same test `spa.py` uses to serve the SPA).
  A ported artboard uses `spa_sources`, the SPA shell sources (`web/src/shell`,
  `web/src/style.css`) and `spa_prepare`. A route that is ported but has no
  `spa_sources` stops with a `FidelityError` that names the artboard and
  says the harness needs its SPA sources.
- `source_hash` and `source_files` cover `*.py`, `*.vue`, `*.ts` and
  `*.css` under a source folder.
- Before shooting a ported artboard, `shoot` builds the frontend
  (`npm run build` in `web/`) unless `web/dist/index.html` is newer than
  every file under `web/src`.
- `2a` gets `spa_sources = ("web/src/screens/transactions", "web/src/components")`
  and `spa_prepare = "ledger_spa"`. `_prepare_ledger_spa` reaches the state
  the artboard draws through roles and labels only, which is the contract the
  SPA screen must meet:
  - the type filter is a control labelled `Type`; it is set to `Expense`;
  - grouping is a button named `Week`, exact;
  - the first three ledger rows are selected through checkboxes whose
    accessible names start with `Select`;
  - the pointer is moved to (0, 0) before the shot.
- The other artboards get no `spa_sources` here; each wave that ports one
  adds them, with its own prepare hook, in a harness plan of its own.

## Not in scope

- Changing what the critic compares, the tile threshold or the report format.
- Fixing the `open` rows of the existing reports (chore of 2026-12-13).
- The SPA transactions screen itself.

## Acceptance criteria

- `uv run pytest tests/unit/harness -q`
- `uv run python -c "import importlib.util,sys; s=importlib.util.spec_from_file_location('rf','scripts/restyle_fidelity.py'); m=importlib.util.module_from_spec(s); sys.modules['rf']=m; s.loader.exec_module(m); a=m.BY_ID['2a']; assert a.spa_sources and a.spa_prepare=='ledger_spa'"`
- `./scripts/verify.sh`

## Tests

- A unit test in `tests/unit/harness/` that a route listed in
  `PORTED_PATHS` selects `spa_sources`, and that a ported route without them
  raises `FidelityError` naming the artboard.
- A unit test that `source_hash` changes when a `.vue` file under an SPA
  source changes.

## BDD

None: this is tooling, with no user-facing behaviour.

## Open questions

- Should the build step live in `shoot` or be left to the caller? Default:
  in `shoot`, because a stale `web/dist` would photograph the wrong screen.

## Implementation notes

- **Build output path.** The Scope says `web/dist/index.html`, but Vite's
  `build.outDir` is `src/kaleta/web_dist` (`kaleta.spa.BUILD_DIR`), which is
  what the app serves. `FrontendBuild` compares against
  `BUILD_DIR / "index.html"`; a check on `web/dist` would never find a build
  and would rebuild on every shoot.
- **Open question (build in `shoot` or the caller):** default taken, the
  build is in `shoot`. It runs once, before the browser starts, and only when
  a target is ported. It also runs with `--base-url`, since that app serves
  the same `BUILD_DIR`.
- **Ported test.** `Artboard.is_ported` calls `kaleta.spa.is_spa_path`, the
  function `security_headers.py` uses to tell an SPA path from a NiceGUI one,
  over the same `PORTED_PATHS` `register_spa` serves. It is imported inside
  the method, so loading the script and `split` do not import the app;
  `check`, `critique` and `shoot` do import `kaleta.spa`, for every artboard,
  ported or not, because each must know which side it is looking at.
  `all_sources()` and `active_prepare()` pick the side; `source_hash`,
  `source_files`, the critic's allowed reads and the shooter's prepare hook
  all go through them, so no caller reads `sources` or `prepare` directly.
- **Stop before the build.** `shoot` checks every target's sources before it
  builds, so a ported artboard with no `spa_sources` fails at once with the
  `FidelityError`, not after a minute of `npm run build`.
- **Suffixes.** A source folder now hashes `.py`, `.vue`, `.ts` and `.css`.
  No file under `src/kaleta/views` has the new suffixes, so every existing
  report's `views_hash` is unchanged (checked against `main`: the 13 hashes
  are identical).
- **`2a` SPA sources.** `web/src/screens/transactions` does not exist yet;
  nothing reads it until `/transactions` is in `PORTED_PATHS`, and the
  "source not found" error then points at the missing screen.
- `_prepare_ledger_spa` uses only `get_by_label("Type")`, the `Expense`
  option, the `Week` button and checkboxes named `^Select`, then moves the
  pointer to (0, 0). Not run against a real screen: there is none yet. A
  header checkbox named `Select all…` is excluded, and fewer than three row
  checkboxes is a `FidelityError`, not a shot of a ledger with nothing
  selected (both raised by the critic).
- **Staleness inputs.** Besides `web/src`, a newer `web/index.html`,
  `web/vite.config.ts` or `web/package-lock.json` also counts as stale: each
  changes the build as much as a source file does. A deleted source file is
  not detected by mtimes; `npm run build` by hand covers that rare case.
- Dark mode (`_go_dark`) and the drawer toggle remain NiceGUI-shaped; no
  ported artboard is dark yet, so this is left to the wave that ports one.

## Implementation

Landed on 2026-12-22 (PR #570).

| SHA | Author | Date | Message |
|---|---|---|---|
| `47c6e02b` | Dawid Adamski | 2026-12-22 | Merge pull request #570 from DawidAdamski/plan/spa-fidelity-sources |

**Files changed:**
- docs/harness/runs/spa-fidelity-sources.jsonl
- docs/plans/README.md
- docs/plans/spa-fidelity-sources.md
- scripts/restyle_fidelity.py
- tests/unit/harness/test_fidelity_spa_sources.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
