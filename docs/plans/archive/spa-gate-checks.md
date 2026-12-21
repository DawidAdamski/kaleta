---
plan_id: spa-gate-checks
title: The gate checks the frontend too
area: harness
effort: small
status: archived
archived_at: 2026-12-21
harness: true
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# The gate checks the frontend too

Parent: [leave-nicegui](../leave-nicegui.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).


## Intent

`./scripts/verify.sh` is the definition of done, and it knows nothing about
`web/`. Without this plan a broken frontend passes the gate.

## Scope

- `verify.sh` runs the frontend's install from the lockfile, type check, lint,
  format check and component tests when `web/` exists. The checks that do not
  depend on each other run at the same time.
- It regenerates the API client and fails if the result differs from the
  committed one.
- A change under `web/` forces the end-to-end run, as `src/kaleta/views/` does.
- The green-washing rules learn the TypeScript equivalents: `eslint-disable`,
  `@ts-ignore`, `@ts-expect-error`, `as any`, and skipped tests.
- `web/` gets a risk class in the profile.

Not in scope: thresholds of the critic.

## Acceptance criteria

- `uv run pytest scripts/harness/tests -q`
- `grep -q "web/" scripts/verify.sh`
- `./scripts/verify.sh --e2e`
- `[manual]` The owner signed the new profile version.

## Touchpoints

- `scripts/verify.sh`, `docs/harness/profile.toml`, `scripts/harness/`,
  `docs/goal-mode.md`

## Open questions

- Node missing on a contributor's machine. Default: fail with a hint. A skipped
  check must not look like a pass.

This plan changes the harness (ADR-39): implement it in a
`KALETA_HARNESS_MAINTAINER=1 claude` session.

## Implementation notes

### Decisions

- **Missing Node (open question): the default.** `verify.sh` stops at its
  start, before the database and the other checks, with a hint. npm refuses a
  Node that is too old itself, because `web/.npmrc` sets `engine-strict`.
- **The checks live in `scripts/harness/web_checks.sh`**, which `verify.sh`
  calls twice: `--tools` at the start, the checks before the test suites. The
  folder is protected already, and a script of its own can be tested with a
  stand-in for npm.
- **"Regenerates the API client and fails if it differs"** is the existing
  `npm run generate:check`, the same command as in CI. It writes nothing under
  `src/`.
- **Forced e2e.** `verify.sh` asked `git diff HEAD`, which does not list new
  files, and a new screen is a new file. It asks `git status` now, for
  `src/kaleta/views/` as well. The gate compares with the merge base, as
  before.
- **Outcomes of the new rules** follow their Python twins: a skipped test
  blocks as `pytest.skip` does; `@ts-ignore`, `@ts-expect-error` and `as any`
  warn as `type: ignore` does. `eslint-disable` has no twin and warns.
  Included as the same thing in another spelling: `.only`, `.todo`, `.fails`,
  `.skipIf`, `.runIf`, `xit`, `@ts-nocheck` and an inline `/* eslint … */`.
  The generated client is excluded.
- **Risk class.** `web/` is medium, as the views are. The two session files
  are high, as `src/kaleta/auth/` is. `web/tests/` is low, as `tests/` is.
- `AGENTS.md` (rule 8), `CONTRIBUTING.md`, `docs/tech-stack.md` and
  `/implement-plan` say the same as the gate. They are not in the touchpoints.

### For the owner

- The profile is version 4 with `signed = 2026-12-21`. That date is a
  proposal: the owner reads the change and signs it by merging.
- `plan_runner.sh` does not allow its headless session to run `npm`. The gate
  works there, but a session that writes a screen needs it. Out of scope; it is
  in `docs/plans/chores.md`.

### Checked by hand

In a scratch clone with the real npm packages, `web_checks.sh` passed in 11
seconds. With a changed `api.d.ts`, a type error, an `as any`, a badly
formatted file and a failing test planted, it exited 1 and named all five
checks.

## Implementation

Landed on 2026-12-21 (PR #557).

| SHA | Author | Date | Message |
|---|---|---|---|
| `d9850611` | Dawid Adamski | 2026-12-21 | Merge pull request #557 from DawidAdamski/plan/spa-gate-checks |

**Files changed:**
- .claude/commands/implement-plan.md
- AGENTS.md
- CONTRIBUTING.md
- docs/goal-mode.md
- docs/harness/profile.toml
- docs/harness/runs/spa-gate-checks.jsonl
- docs/plans/chores.md
- docs/plans/spa-gate-checks.md
- docs/tech-stack.md
- scripts/harness/gate.py
- scripts/harness/tests/test_judge.py
- scripts/harness/tests/test_web_checks.py
- scripts/harness/web_checks.sh
- scripts/verify.sh

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
