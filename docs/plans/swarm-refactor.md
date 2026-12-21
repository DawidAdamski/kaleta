---
plan_id: swarm-refactor
title: Refactor services and API with parallel agents
area: architecture
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Refactor services and API with parallel agents

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

After NiceGUI is gone, what is left is the code that stays. Bring it under the
readability limits, with many agents at once and without changing behaviour.

This is a parent plan. Each module is one lane: one branch and one pull request.

## Starting point (2026-12-21)

In `src/kaleta/services/`: 38 functions over 60 lines, 47 with more than 10 local
variables and 22 with a complexity over 10. `parse_csv`, `detect_candidates` and
`forecast_account` lead the list. Measure again before starting; the ports will
have changed it.

## Method

1. **Map (read only, 20 to 50 agents).** Per module: what is too large, who calls
   it, which tests pin it down. The coordinator builds a dependency graph and
   picks lanes that share no files.
2. **Pin.** Where coverage is thin, characterisation tests land first, in their
   own pull request, reviewed before any refactoring starts.
3. **Refactor (writing agents).** One agent, one module, one worktree, one branch,
   one test database on its own port. It runs the linters, mypy and the tests of
   its module.
4. **Review (read only).** An agent that did not write the change looks for
   changed behaviour, and a second one for security in high-risk paths.
5. **Merge, one at a time.** The coordinator rebases, runs the full
   `./scripts/verify.sh`, and opens the pull request.

## How many agents

The coordinator decides per wave and says how many and why. The session limit is
128 (`CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS`).

- Reading and reviewing: 20 to 50.
- Writing: start at 4, then 8, then more, while merged changes per hour rise.
- Full verification and merging: 1.
- Step back when test databases die, lanes conflict, or finished lanes wait for
  review longer than they took to write.

## Rules

- No change in behaviour. No new features. No schema changes.
- Only the coordinator edits shared files: `pyproject.toml`, translations,
  `docs/bdd.md`, `services/__init__.py`.
- An existing test is not edited in the pull request that refactors its module.
- `auth/`, `crypto/`, `db/` and tenancy code are done last, one lane at a time.
- A module that reads better as it is stays as it is, with a one-line reason.
  The limits are a prompt to look, not a target.

## Scope

- In: `src/kaleta/services/`, `src/kaleta/api/`, `src/kaleta/schemas/`.
- Not in scope: `web/`, which has its limits from the start; migrations; tests
  beyond step 2.

## Acceptance criteria

- `uv run ruff check --preview --select C901,PLR1702 --config lint.mccabe.max-complexity=10 --config lint.pylint.max-nested-blocks=3 src/kaleta/services src/kaleta/api`
- `uv run mypy src/`
- `./scripts/verify.sh --e2e`
- `[manual]` Exceptions are listed with a reason in Implementation notes.

An accepted exception carries a `noqa` for that one rule, with its reason, so the
first command can pass. The gate has no rule for `noqa`, so the reviewing agent
checks every reason.

## Touchpoints

- `src/kaleta/services/`, `src/kaleta/api/`, `pyproject.toml`

## Open questions

- Making the limits permanent in `pyproject.toml`. Default: yes, in the last lane.

## Implementation notes

(filled in as work progresses)
