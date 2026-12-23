---
plan_id: spa-fidelity-drawer
title: The fidelity shooter waits for the SPA shell before setting the drawer
area: harness
effort: small
status: archived
archived_at: 2026-12-22
harness: true
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# The fidelity shooter waits for the SPA shell before setting the drawer

Parent: [leave-nicegui](../leave-nicegui.md). Follows [spa-fidelity-sources](spa-fidelity-sources.md).

## Intent

`Shooter._set_drawer` in `scripts/restyle_fidelity.py` counts the
`[data-drawer-mini-toggle]` right after `goto`. The SPA draws its shell only
after its scripts load, so the count is 0, the hook returns, and a ported
screen is shot with the 236px drawer. Artboard `2a` is drawn with the 64px
rail, so every `/transactions` shot is compared against a layout it was never
shown in. Found in `plan/spa-screen-transactions`, where the shot with the
rail was confirmed by hand.

## Scope

- In `_set_drawer`, return early only when `state is None`; otherwise wait
  until the shell is ready (`networkidle`, or the toggle itself becoming
  visible, with a bounded timeout) before counting the toggle.
- A NiceGUI screen keeps the behaviour it has today.

## Not in scope

- Anything else in the shooter, the critic or the report format.

## Acceptance criteria

- `uv run pytest tests/unit/harness -q`
- `./scripts/verify.sh`

## Tests

- A unit test with a stub page whose toggle appears only after a wait: the
  drawer is set to mini.

## BDD

None: tooling.

## Implementation notes

- The wait polls `toggle.count()` every `Shooter.DRAWER_POLL_MS` (100 ms) for
  at most `Shooter.DRAWER_WAIT_MS` (10 s), counted in polls, not wall-clock
  time. Chosen over `networkidle` or `locator.wait_for(state="visible")`:
  `wait_for` raises playwright's `TimeoutError`, which would need a runtime
  playwright import in a module that imports it only under `TYPE_CHECKING`,
  and `networkidle` says nothing about whether the toggle was drawn. Counting
  polls also keeps the stub test deterministic.
- NiceGUI screens: `src/kaleta/views/layout.py` renders the toggle with the
  page, so the first `count()` finds it and no wait happens; the behaviour is
  unchanged. A shell that never draws a toggle is still shot as it stands,
  now after the bounded wait.
- `_set_drawer` became a `classmethod` to read the two constants; the call
  site (`self._set_drawer(page, artboard.drawer)`) is unchanged.
- Tests: `tests/unit/harness/test_fidelity_drawer.py` (toggle drawn after five
  waits → clicked into mini; toggle present at once → no poll; already mini →
  no click; never drawn → gives up after exactly the bounded number of polls;
  `state=None` → page untouched).
- `uv run mypy scripts/restyle_fidelity.py` reports 4 errors on `main` too
  (`gate_log`, `kaleta` without `py.typed`, one `no-any-return`); none come
  from this change, and verify.sh's mypy covers `src/`.
- Gate attempt 1 judged a diff of 261 files (CI, AGENTS.md, BDD retags, a
  `# type: ignore`, removed assertions in `test_dedupe_merge_links.py`): the
  local `main` ref stood at a6076fdb while this branch was cut from
  `origin/main` 926d0aff, so `merge-base HEAD main` reached back past merged
  PRs. None of those files is in this branch. Local `main` was fast-forwarded
  to `origin/main` (not checked out in any worktree); the diff under judgement
  is now the four files of this plan.

## Implementation

Landed on 2026-12-22 (PR #572).

| SHA | Author | Date | Message |
|---|---|---|---|
| `a29eb2d3` | Dawid Adamski | 2026-12-22 | Merge pull request #572 from DawidAdamski/plan/spa-fidelity-drawer |

**Files changed:**
- docs/harness/runs/spa-fidelity-drawer.jsonl
- docs/plans/README.md
- docs/plans/spa-fidelity-drawer.md
- scripts/restyle_fidelity.py
- tests/unit/harness/test_fidelity_drawer.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
