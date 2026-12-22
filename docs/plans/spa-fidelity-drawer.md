---
plan_id: spa-fidelity-drawer
title: The fidelity shooter waits for the SPA shell before setting the drawer
area: harness
effort: small
status: draft
harness: true
roadmap_ref: ../roadmap.md#leave-nicegui
---

# The fidelity shooter waits for the SPA shell before setting the drawer

Parent: [leave-nicegui](leave-nicegui.md). Follows [spa-fidelity-sources](archive/spa-fidelity-sources.md).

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

(empty)
