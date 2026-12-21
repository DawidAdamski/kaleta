---
plan_id: spa-gate-checks
title: The gate checks the frontend too
area: harness
effort: small
status: draft
harness: true
roadmap_ref: ../roadmap.md#leave-nicegui
---

# The gate checks the frontend too

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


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

(filled in as work progresses)
