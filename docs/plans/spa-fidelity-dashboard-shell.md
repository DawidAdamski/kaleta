---
plan_id: spa-fidelity-dashboard-shell
title: The dashboard's artboards 1c and 1d pass on the SPA
area: harness
effort: small
status: draft
harness: true
roadmap_ref: ../roadmap.md#leave-nicegui
---

# The dashboard's artboards 1c and 1d pass on the SPA

Split out of [spa-insight-wave-c](archive/spa-insight-wave-c.md) by the owner on 2026-12-30.
Run it in a maintainer session (`KALETA_HARNESS_MAINTAINER=1 claude`).

## Intent

The dashboard moved to the SPA in insight wave C, and `check 1f` passes. Two
artboards are left, for reasons outside the dashboard:

- **1c (light):** the last open row of `docs/design/restyle/fidelity/1c.md` is the
  full drawer's rhythm: about 16px between entries in `web/src/shell/shell.css`,
  where 1c draws 3px (and its group headings tighter). The drawer is shared by every
  SPA page, and only 1c and 1d draw it full; the other artboards draw the mini rail.
- **1d (dark):** `restyle_fidelity.py` cannot shoot it. `Shooter._go_dark` clicks
  `button:has(i.q-icon:text-is('dark_mode'))`; the SPA's outlined icon puts the text
  in an inner span, so the shot waits and fails.

## Scope

- The harness: `_go_dark` also finds the SPA's toggle (`[data-testid='dark-toggle']`),
  or sets dark mode through `PATCH /api/v1/session`; a test in `tests/unit/harness/`.
- The shell: the full drawer's spacing as 1c draws it, if the owner still wants it
  once the cost is known: every ported screen's fidelity hash covers `shell.css`, so
  each of their reports is shot and critiqued again in the same branch.
- Not in scope: any other dashboard change; the mini rail.

## Acceptance criteria

- `uv run python scripts/restyle_fidelity.py check 1c`
- `uv run python scripts/restyle_fidelity.py check 1d`
- `uv run python scripts/restyle_fidelity.py check 1f`
- `./scripts/verify.sh --e2e`

## Open questions

- Change the shell, or record the drawer's spacing as a deviation in 1c with the
  reason above? Default: ask the owner with the number of reports a change restales.

## Implementation notes
